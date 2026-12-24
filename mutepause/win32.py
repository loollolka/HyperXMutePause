"""The part of the Windows API that the window and the tray icon use, described for ctypes."""
import ctypes
from ctypes import POINTER, c_int, c_ssize_t, c_void_p, wintypes as w

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")

LRESULT = c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
FONTENUMPROC = ctypes.WINFUNCTYPE(c_int, c_void_p, c_void_p, w.DWORD, w.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", w.UINT), ("style", w.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", c_int), ("cbWndExtra", c_int),
                ("hInstance", w.HINSTANCE), ("hIcon", w.HICON), ("hCursor", w.HANDLE), ("hbrBackground", w.HBRUSH),
                ("lpszMenuName", w.LPCWSTR), ("lpszClassName", w.LPCWSTR), ("hIconSm", w.HICON)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", w.HDC), ("fErase", w.BOOL), ("rcPaint", w.RECT), ("fRestore", w.BOOL), ("fIncUpdate", w.BOOL),
                ("rgbReserved", w.BYTE * 32)]


class DRAWITEMSTRUCT(ctypes.Structure):
    _fields_ = [("CtlType", w.UINT), ("CtlID", w.UINT), ("itemID", w.UINT), ("itemAction", w.UINT), ("itemState", w.UINT),
                ("hwndItem", w.HWND), ("hDC", w.HDC), ("rcItem", w.RECT), ("itemData", ctypes.c_size_t)]


class LOGFONTW(ctypes.Structure):
    _fields_ = [("lfHeight", w.LONG), ("lfWidth", w.LONG), ("lfEscapement", w.LONG), ("lfOrientation", w.LONG), ("lfWeight", w.LONG),
                ("lfItalic", w.BYTE), ("lfUnderline", w.BYTE), ("lfStrikeOut", w.BYTE), ("lfCharSet", w.BYTE),
                ("lfOutPrecision", w.BYTE), ("lfClipPrecision", w.BYTE), ("lfQuality", w.BYTE), ("lfPitchAndFamily", w.BYTE),
                ("lfFaceName", w.WCHAR * 32)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("rcMonitor", w.RECT), ("rcWork", w.RECT), ("dwFlags", w.DWORD)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("hWnd", w.HWND), ("uID", w.UINT), ("uFlags", w.UINT), ("uCallbackMessage", w.UINT),
                ("hIcon", w.HICON), ("szTip", w.WCHAR * 128), ("dwState", w.DWORD), ("dwStateMask", w.DWORD),
                ("szInfo", w.WCHAR * 256), ("uVersion", w.UINT), ("szInfoTitle", w.WCHAR * 64), ("dwInfoFlags", w.DWORD),
                ("guidItem", w.BYTE * 16), ("hBalloonIcon", w.HICON)]


for _dll, _functions in {
    user32: {
        "AdjustWindowRectExForDpi": (w.BOOL, POINTER(w.RECT), w.DWORD, w.BOOL, w.DWORD, w.UINT),
        "AllowSetForegroundWindow": (w.BOOL, w.DWORD),
        "AppendMenuW": (w.BOOL, w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR),
        "BeginPaint": (w.HDC, w.HWND, POINTER(PAINTSTRUCT)),
        "ChangeWindowMessageFilterEx": (w.BOOL, w.HWND, w.UINT, w.DWORD, c_void_p),
        "CreatePopupMenu": (w.HMENU,),
        "CreateWindowExW": (w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, c_int, c_int, c_int, c_int, w.HWND, w.HMENU, w.HINSTANCE, c_void_p),
        "DefWindowProcW": (LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM),
        "DestroyIcon": (w.BOOL, w.HICON),
        "DestroyMenu": (w.BOOL, w.HMENU),
        "DestroyWindow": (w.BOOL, w.HWND),
        "DispatchMessageW": (LRESULT, POINTER(w.MSG)),
        "DrawTextW": (c_int, w.HDC, w.LPCWSTR, c_int, POINTER(w.RECT), w.UINT),
        "EndPaint": (w.BOOL, w.HWND, POINTER(PAINTSTRUCT)),
        "FillRect": (c_int, w.HDC, POINTER(w.RECT), w.HBRUSH),
        "FindWindowW": (w.HWND, w.LPCWSTR, w.LPCWSTR),
        "GetClientRect": (w.BOOL, w.HWND, POINTER(w.RECT)),
        "ClientToScreen": (w.BOOL, w.HWND, POINTER(w.POINT)),
        "GetCursorPos": (w.BOOL, POINTER(w.POINT)),
        "GetDC": (w.HDC, w.HWND),
        "GetDpiForSystem": (w.UINT,),
        "GetDpiForWindow": (w.UINT, w.HWND),
        "GetFocus": (w.HWND,),
        "GetMessageW": (c_int, POINTER(w.MSG), w.HWND, w.UINT, w.UINT),
        "GetMonitorInfoW": (w.BOOL, w.HMONITOR, POINTER(MONITORINFO)),
        "GetSystemMetrics": (c_int, c_int),
        "GetSystemMetricsForDpi": (c_int, c_int, w.UINT),
        "GetWindowRect": (w.BOOL, w.HWND, POINTER(w.RECT)),
        "GetWindowThreadProcessId": (w.DWORD, w.HWND, POINTER(w.DWORD)),
        "InvalidateRect": (w.BOOL, w.HWND, POINTER(w.RECT), w.BOOL),
        "IsDialogMessageW": (w.BOOL, w.HWND, POINTER(w.MSG)),
        "IsIconic": (w.BOOL, w.HWND),
        "IsWindowVisible": (w.BOOL, w.HWND),
        "KillTimer": (w.BOOL, w.HWND, ctypes.c_size_t),
        "LoadCursorW": (w.HANDLE, w.HINSTANCE, c_void_p),
        "MessageBoxW": (c_int, w.HWND, w.LPCWSTR, w.LPCWSTR, w.UINT),
        "MonitorFromPoint": (w.HMONITOR, w.POINT, w.DWORD),
        "PeekMessageW": (w.BOOL, POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT),
        "PostMessageW": (w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM),
        "PostQuitMessage": (None, c_int),
        "PrintWindow": (w.BOOL, w.HWND, w.HDC, w.UINT),
        "RegisterClassExW": (w.ATOM, POINTER(WNDCLASSEXW)),
        "RegisterWindowMessageW": (w.UINT, w.LPCWSTR),
        "ReleaseDC": (c_int, w.HWND, w.HDC),
        "SendMessageW": (LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM),
        "SetCursor": (w.HANDLE, w.HANDLE),
        "SetForegroundWindow": (w.BOOL, w.HWND),
        "SetProcessDpiAwarenessContext": (w.BOOL, c_void_p),
        "SetTimer": (ctypes.c_size_t, w.HWND, ctypes.c_size_t, w.UINT, c_void_p),
        "SetWindowPos": (w.BOOL, w.HWND, w.HWND, c_int, c_int, c_int, c_int, w.UINT),
        "SetWindowTextW": (w.BOOL, w.HWND, w.LPCWSTR),
        "ShowWindow": (w.BOOL, w.HWND, c_int),
        "TrackPopupMenuEx": (c_int, w.HMENU, w.UINT, c_int, c_int, w.HWND, c_void_p),
        "TranslateMessage": (w.BOOL, POINTER(w.MSG)),
        "UpdateWindow": (w.BOOL, w.HWND),
        "WindowFromPoint": (w.HWND, w.POINT),
    },
    gdi32: {
        "BitBlt": (w.BOOL, w.HDC, c_int, c_int, c_int, c_int, w.HDC, c_int, c_int, w.DWORD),
        "CreateCompatibleBitmap": (w.HBITMAP, w.HDC, c_int, c_int),
        "CreateCompatibleDC": (w.HDC, w.HDC),
        "CreateFontIndirectW": (w.HFONT, POINTER(LOGFONTW)),
        "CreateSolidBrush": (w.HBRUSH, w.COLORREF),
        "DeleteDC": (w.BOOL, w.HDC),
        "DeleteObject": (w.BOOL, w.HGDIOBJ),
        "EnumFontFamiliesExW": (c_int, w.HDC, POINTER(LOGFONTW), FONTENUMPROC, w.LPARAM, w.DWORD),
        "SelectObject": (w.HGDIOBJ, w.HDC, w.HGDIOBJ),
        "SetBkColor": (w.COLORREF, w.HDC, w.COLORREF),
        "SetBkMode": (c_int, w.HDC, c_int),
        "SetTextColor": (w.COLORREF, w.HDC, w.COLORREF),
    },
    shell32: {
        "SetCurrentProcessExplicitAppUserModelID": (ctypes.c_long, w.LPCWSTR),
        "Shell_NotifyIconW": (w.BOOL, w.DWORD, POINTER(NOTIFYICONDATAW)),
    },
    kernel32: {
        "GetModuleHandleW": (w.HMODULE, w.LPCWSTR),
    },
    dwmapi: {
        "DwmSetWindowAttribute": (ctypes.c_long, w.HWND, w.DWORD, c_void_p, w.DWORD),
        "DwmFlush": (ctypes.c_long,),
    },
}.items():
    for _name, (_result, *_arguments) in _functions.items():
        _function = getattr(_dll, _name)
        _function.restype, _function.argtypes = _result, _arguments

# window messages
WM_DESTROY, WM_PAINT, WM_CLOSE, WM_ERASEBKGND = 0x0002, 0x000F, 0x0010, 0x0014
WM_SETTINGCHANGE, WM_SETCURSOR, WM_DRAWITEM, WM_SETFONT = 0x001A, 0x0020, 0x002B, 0x0030
WM_ENDSESSION, WM_CONTEXTMENU, WM_SETICON, WM_COMMAND, WM_TIMER = 0x0016, 0x007B, 0x0080, 0x0111, 0x0113
WM_CHANGEUISTATE, WM_CTLCOLORSTATIC, WM_DEVICECHANGE, WM_DPICHANGED, WM_APP = 0x0127, 0x0138, 0x0219, 0x02E0, 0x8000


def low_word(value: int) -> int:
    return value & 0xFFFF


def high_word(value: int) -> int:
    return value >> 16 & 0xFFFF


def signed_word(value: int) -> int:
    return value - 0x10000 if value & 0x8000 else value


def colorref(color: int) -> int:
    """0xRRGGBB to the 0xBBGGRR of GDI."""
    return (color & 0xFF) << 16 | color & 0xFF00 | color >> 16


def module_handle() -> int:
    return kernel32.GetModuleHandleW(None)


def pump(window: int) -> None:
    """The message loop. Ends after PostQuitMessage."""
    message = w.MSG()
    while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        if not user32.IsDialogMessageW(window, ctypes.byref(message)):  # Tab, Space and Enter
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))


class Buffer:
    """Drawing goes to memory first, so that nothing flickers."""

    def __init__(self, target: int, width: int, height: int, copy: bool = True) -> None:
        self.target, self.width, self.height, self.copy = target, width, height, copy

    def __enter__(self) -> "Buffer":
        self.dc = gdi32.CreateCompatibleDC(self.target)
        self.bitmap = gdi32.CreateCompatibleBitmap(self.target, self.width, self.height)
        self.before = gdi32.SelectObject(self.dc, self.bitmap)
        gdi32.SetBkMode(self.dc, 1)  # TRANSPARENT
        return self

    def __exit__(self, *_) -> None:
        if self.copy:
            gdi32.BitBlt(self.target, 0, 0, self.width, self.height, self.dc, 0, 0, 0x00CC0020)  # SRCCOPY
        gdi32.SelectObject(self.dc, self.before)
        gdi32.DeleteObject(self.bitmap)
        gdi32.DeleteDC(self.dc)
