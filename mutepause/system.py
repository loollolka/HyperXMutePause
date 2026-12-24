"""What the program needs from Windows besides its window: folders, autostart, one running copy,
the old version of the program, the names of players, the light or dark theme."""
import ctypes
import os
import subprocess
import sys
import winreg
import zlib
from ctypes import wintypes as w
from functools import lru_cache
from pathlib import Path

from . import NAME

SCRIPT = "hyperx_mute_pause.py"
SOURCE_FOLDER = Path(__file__).resolve().parent.parent

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
ole32 = ctypes.WinDLL("ole32")
ntdll = ctypes.WinDLL("ntdll")

kernel32.CreateMutexW.restype = w.HANDLE
kernel32.CreateMutexW.argtypes = [w.LPCVOID, w.BOOL, w.LPCWSTR]
kernel32.CloseHandle.argtypes = [w.HANDLE]
kernel32.SetDllDirectoryW.argtypes = [w.LPCWSTR]
kernel32.LocalFree.argtypes = [ctypes.c_void_p]
kernel32.CreateToolhelp32Snapshot.restype = w.HANDLE
kernel32.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
kernel32.OpenProcess.restype = w.HANDLE
kernel32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
kernel32.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
kernel32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
shell32.CommandLineToArgvW.restype = ctypes.POINTER(w.LPWSTR)
shell32.CommandLineToArgvW.argtypes = [w.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
shell32.SHParseDisplayName.argtypes = [w.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), w.ULONG, ctypes.c_void_p]
shell32.SHGetNameFromIDList.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
ntdll.NtQueryInformationProcess.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.ULONG, ctypes.POINTER(w.ULONG)]


# --- folders and the command line ---------------------------------------------

def keep_dlls_private() -> None:
    """The .exe unpacks itself into a temporary folder, and programs that it starts would look for DLLs there too.
    One that keeps such a file open, for example a text editor with the log, would not let the folder be deleted."""
    folder = getattr(sys, "_MEIPASS", None)
    if folder:
        os.add_dll_directory(folder)  # only for this program
        kernel32.SetDllDirectoryW(None)


def data_folder() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / NAME


def instance_name(folder: Path) -> str:
    """The usual name, or a name of its own for a copy that was started with --data=<folder>."""
    if folder == data_folder():
        return NAME
    return f"{NAME}-{zlib.crc32(str(folder.resolve()).lower().encode('utf-8')):08x}"


def own_command(*arguments: str) -> str:
    """The command that starts this program again: the .exe, or pythonw with the script."""
    if getattr(sys, "frozen", False):
        parts = [sys.executable]
    else:
        python = Path(sys.executable)
        windowless = python.with_name("pythonw.exe")
        parts = [str(windowless if windowless.exists() else python), str(SOURCE_FOLDER / SCRIPT)]
    return " ".join([f'"{part}"' for part in parts] + list(arguments))


def split_command(command: str) -> list[str]:
    if not command.strip():
        return []  # Windows would return the path of this program instead
    count = ctypes.c_int()
    parts = shell32.CommandLineToArgvW(command, ctypes.byref(count))
    if not parts:
        return []
    try:
        return [parts[i] for i in range(count.value)]
    finally:
        kernel32.LocalFree(parts)


# --- start with Windows ---------------------------------------------------------

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


class Autostart:
    """One value in the registry of the current user. No administrator rights are needed."""

    def __init__(self, command: str, name: str = NAME, run_key: str = RUN_KEY, approved_key: str = APPROVED_KEY) -> None:
        self.command = command
        self.name = name
        self.run_key = run_key
        self.approved_key = approved_key

    def _read(self, key: str):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
                return winreg.QueryValueEx(handle, self.name)[0]
        except OSError:
            return None

    def _delete(self, key: str) -> None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, access=winreg.KEY_SET_VALUE) as handle:
                winreg.DeleteValue(handle, self.name)
        except FileNotFoundError:
            pass

    def _write(self) -> None:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, self.run_key, access=winreg.KEY_SET_VALUE) as handle:
            winreg.SetValueEx(handle, self.name, 0, winreg.REG_SZ, self.command)

    def enabled(self) -> bool:
        """Also False when the user switched the program off in Task Manager or in Windows Settings."""
        if not self._read(self.run_key):
            return False
        approved = self._read(self.approved_key)
        return not (isinstance(approved, bytes) and approved and approved[0] & 1)

    def set(self, on: bool) -> None:
        if on:
            self._write()
        else:
            self._delete(self.run_key)
        self._delete(self.approved_key)  # a mark from Task Manager would win over the switch in the window

    def repair(self) -> bool:
        """After the program was moved: corrects the path if nothing is left at the old place."""
        command = self._read(self.run_key)
        if not isinstance(command, str) or command == self.command:
            return False
        files = [part for part in split_command(command) if part.lower().endswith((".exe", ".py"))]
        if files and all(os.path.exists(file) for file in files):
            return False
        self._write()
        return True


# --- one running copy -------------------------------------------------------------

class SingleInstance:
    """The first copy keeps a named mutex for as long as it runs."""

    def __init__(self, name: str) -> None:
        self.handle = kernel32.CreateMutexW(None, False, f"Local\\{name}")
        self.first = ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


# --- the old version ----------------------------------------------------------------

class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("th32ProcessID", w.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", w.DWORD), ("cntThreads", w.DWORD), ("th32ParentProcessID", w.DWORD),
                ("pcPriClassBase", w.LONG), ("dwFlags", w.DWORD), ("szExeFile", w.WCHAR * 260)]


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [("Length", w.USHORT), ("MaximumLength", w.USHORT), ("Buffer", ctypes.c_void_p)]


kernel32.Process32FirstW.argtypes = kernel32.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]

PROCESS_TERMINATE, PROCESS_QUERY_LIMITED_INFORMATION, SYNCHRONIZE = 0x0001, 0x1000, 0x100000


def processes() -> list[tuple[int, int, str]]:
    """(id, id of the parent, file name) of every process."""
    found = []
    snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
    entry = PROCESSENTRY32W(dwSize=ctypes.sizeof(PROCESSENTRY32W))
    more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        found.append((entry.th32ProcessID, entry.th32ParentProcessID, entry.szExeFile))
        more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    kernel32.CloseHandle(snapshot)
    return found


def command_line(process) -> str:
    """The command line of a process that was opened with PROCESS_QUERY_LIMITED_INFORMATION."""
    size = w.ULONG(0)
    ntdll.NtQueryInformationProcess(process, 60, None, 0, ctypes.byref(size))  # ProcessCommandLineInformation
    if not size.value:
        return ""
    buffer = ctypes.create_string_buffer(size.value)
    if ntdll.NtQueryInformationProcess(process, 60, buffer, size.value, ctypes.byref(size)):
        return ""
    text = UNICODE_STRING.from_buffer(buffer)
    return ctypes.wstring_at(text.Buffer, text.Length // 2) if text.Buffer else ""


def is_old_script(command: str) -> bool:
    """True for the old one-file script. The new version has the same file name, but a folder "mutepause" next to it."""
    for part in split_command(command)[1:]:
        path = Path(part)
        if path.name.lower() == SCRIPT:
            return not (path.is_absolute() and (path.parent / "mutepause").is_dir())
    return False


class OldVersion:
    """Before 1.0 the program was a Python script that a scheduled task started. Two programs that answer
    the same button would undo each other's work, so this one steps back while the old one is running."""

    TASK = "HyperX Mute Pause"

    def running(self) -> list[int]:
        own = {os.getpid(), os.getppid()}  # the parent: python.exe of a virtual environment only starts the real one
        found = []
        for pid, _, name in processes():
            if pid in own or not name.lower().startswith("python"):
                continue
            process = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if process:
                if is_old_script(command_line(process)):
                    found.append(pid)
                kernel32.CloseHandle(process)
        return found

    def _schtasks(self, *arguments: str) -> int:
        try:
            return subprocess.run(["schtasks", *arguments], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW, timeout=20).returncode
        except (OSError, subprocess.SubprocessError):
            return -1

    def has_task(self) -> bool:
        return self._schtasks("/query", "/tn", self.TASK) == 0

    def remove(self) -> bool:
        """Deletes the task and closes the old script. Its folder stays. Returns whether everything worked."""
        done = not self.has_task() or self._schtasks("/delete", "/tn", self.TASK, "/f") == 0
        for pid in self.running():
            process = kernel32.OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not process:
                done = False
                continue
            # the number may already belong to another process: look again before closing anything
            if is_old_script(command_line(process)):
                closed = kernel32.TerminateProcess(process, 0) and kernel32.WaitForSingleObject(process, 3000) == 0
                done = done and bool(closed)
            kernel32.CloseHandle(process)
        return done


# --- names of players -----------------------------------------------------------------

@lru_cache(maxsize=64)
def app_name(app_id: str) -> str:
    """MSEdge -> Microsoft Edge: the name from the Start menu, or a tidied id if the app is not there."""
    if not app_id:
        return "?"
    ole32.CoInitializeEx(None, 0)
    item, text = ctypes.c_void_p(), ctypes.c_void_p()
    if shell32.SHParseDisplayName(f"shell:AppsFolder\\{app_id}", None, ctypes.byref(item), 0, None) == 0:
        result = shell32.SHGetNameFromIDList(item, 0, ctypes.byref(text))  # SIGDN_NORMALDISPLAY
        ole32.CoTaskMemFree(item)
        if result == 0:
            name = ctypes.wstring_at(text)
            ole32.CoTaskMemFree(text)
            if name.strip():
                return name.strip()
    name = app_id.replace("/", "\\").rpartition("\\")[2]
    if "!" in name:  # a Store app: Package.Name_publisherid!App
        package, _, app = name.partition("!")
        name = package.partition("_")[0].rpartition(".")[2] if app.lower() == "app" else app.rpartition(".")[2]
    return name[:-4] if name.lower().endswith(".exe") else name


# --- light or dark ----------------------------------------------------------------------

def _personalize(name: str, default: int) -> int:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return int(winreg.QueryValueEx(key, name)[0])
    except (OSError, ValueError, TypeError):
        return default


def apps_are_dark() -> bool:
    return _personalize("AppsUseLightTheme", 1) == 0


def taskbar_is_dark() -> bool:
    return _personalize("SystemUsesLightTheme", 0) == 0
