"""The program: the options, one running copy, and what the buttons of the window do.

Options, all of them optional:
  --tray               start without the window, only with the icon near the clock
  --autostart=on|off   switch "Start with Windows" and exit
  --lang=en|ru         the language for this run
  --data=<folder>      settings and log in another folder; such a copy is independent of the usual one
  --dry-run            only watch: no commands to players, nothing is sent to the headset
  --shots=<folder>     save pictures of the window with made-up data and exit
"""
import ctypes
import importlib.util
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes as w
from pathlib import Path

from . import NAME, VERSION, settings, system, view
from .lang import T, language, set_language
from .log import Log
from .player import Player
from .system import Autostart, OldVersion, SingleInstance
from .win32 import kernel32, shell32, user32
from .worker import Worker

YES_NO, WARNING, QUESTION, SECOND_BUTTON, FOREGROUND = 0x04, 0x30, 0x20, 0x100, 0x10000
YES = 6


def read_options(arguments: list[str]) -> dict[str, str]:
    """--name=value and --name"""
    return {name: value for name, _, value in (item[2:].partition("=") for item in arguments if item.startswith("--"))}


class App:
    def __init__(self, folder: Path, name: str, options: dict[str, str], saved: settings.Settings, autostart: Autostart) -> None:
        self.log = Log(folder / "log.txt")
        self.settings_file = folder / "settings.json"
        self.settings = saved
        self.dry_run = "dry-run" in options
        self.autostart = autostart
        self.old = OldVersion()
        windows = sys.getwindowsversion()
        self.log(T(f"{NAME} {VERSION} запущен", f"{NAME} {VERSION} started")
                 + f", Windows {windows.major}.{windows.minor}.{windows.build}" + (", dry run" if self.dry_run else ""))
        try:
            if autostart.repair():
                self.log(T("программу перенесли: путь для запуска вместе с Windows исправлен",
                           "the program was moved: the path for starting with Windows is corrected"))
        except OSError:
            self.log.error("autostart")
        self.autostart_on = autostart.enabled()

        from .window import Window  # needs the DPI setting of main()
        self.window = None
        self.worker = Worker(self.settings, self.log, Player(self.log, self.dry_run), self.old,
                             lambda: self.window.post_changed(), self.dry_run)
        self.window = Window(self, name)
        self.worker.start()

    # --- for the window ---

    def page(self):
        return view.describe(self.worker.state)

    def save(self) -> None:
        try:
            settings.save(self.settings_file, self.settings)
        except OSError:
            self.log.error(T("настройки не сохранились", "the settings were not saved"))

    def choose_language(self, code: str) -> None:
        if code != language():
            set_language(code)
            self.settings.language = code
            self.save()
            self.window.refresh()

    def switch_continue(self) -> None:
        self.settings.continue_on_press = not self.settings.continue_on_press
        self.save()
        self.window.refresh()

    def switch_autostart(self) -> None:
        try:
            self.autostart.set(not self.autostart_on)
        except OSError as error:
            self.log.error("autostart")
            self.message(T(f"Windows не дала это изменить: {error}", f"Windows did not allow this change: {error}"), WARNING)
        self.autostart_on = self.autostart.enabled()
        self.window.refresh()

    def remove_old_version(self) -> None:
        if self.worker.state.old_running:
            question = T("Закрыть старый скрипт и удалить задание «HyperX Mute Pause», которое его запускает?\n\n"
                         "Папка со скриптом останется, её можно удалить вручную. Запуск вместе с Windows для этой "
                         "программы включается отдельно, в этом же окне.",
                         "Close the old script and remove the scheduled task \"HyperX Mute Pause\" that starts it?\n\n"
                         "The folder with the script stays, you can delete it yourself. Starting this program with "
                         "Windows is a separate switch in this window.")
        else:
            question = T("Удалить задание «HyperX Mute Pause» из Планировщика заданий?",
                         "Remove \"HyperX Mute Pause\" from Task Scheduler?")
        if self.message(question, YES_NO | QUESTION | SECOND_BUTTON) != YES or self.dry_run:
            return
        done = self.old.remove()
        self.log(T("старая версия убрана", "the old version was removed") if done
                 else T("старую версию не удалось убрать полностью", "the old version was not removed completely"))
        if not done:
            self.message(T("Убрать всё не получилось. Открой Планировщик заданий, удали задание «HyperX Mute Pause» "
                           "и перезагрузи ПК.",
                           "Not everything could be removed. Open Task Scheduler, delete the task \"HyperX Mute Pause\" "
                           "and restart the PC."), WARNING)
        self.worker.look_again()

    def open_log(self) -> None:
        try:
            os.startfile(self.log.path)
        except OSError:  # no program for .txt files
            subprocess.Popen(["notepad.exe", str(self.log.path)])

    def message(self, text: str, kind: int) -> int:
        return user32.MessageBoxW(self.window.hwnd, text, NAME, kind | FOREGROUND)

    def devices_changed(self) -> None:
        self.worker.devices_changed()

    def window_shown(self) -> None:
        self.autostart_on = self.autostart.enabled()  # it can be changed in Task Manager too

    def window_hidden(self) -> None:
        if not self.settings.tray_hint_shown:
            self.settings.tray_hint_shown = True
            self.save()
            self.window.tray.hint(T("Программа работает дальше, её значок рядом с часами. Закрыть совсем: правый щелчок по значку, «Выход».",
                                    "The program keeps running, its icon is near the clock. To close it for good, right-click the icon and choose Exit."))

    def quit(self) -> None:
        self.stop()
        self.window.close()

    def stop(self) -> None:
        if not self.worker.stopping:
            self.worker.stop()
            self.log(T("закрыт", "closed"))


def show_running_copy(name: str) -> None:
    """The program is already running: ask it to show its window."""
    from .window import SHOW_MESSAGE
    for _ in range(50):  # it may be just starting
        window = user32.FindWindowW(name, None)
        if window:
            process = w.DWORD()
            user32.GetWindowThreadProcessId(window, ctypes.byref(process))
            user32.AllowSetForegroundWindow(process.value)
            user32.PostMessageW(window, user32.RegisterWindowMessageW(SHOW_MESSAGE), 0, 0)
            return
        time.sleep(0.1)


def main(arguments: list[str] | None = None) -> int:
    options = read_options(sys.argv[1:] if arguments is None else arguments)
    system.keep_dlls_private()
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # sharp on every monitor
    if "shots" in options:
        from .shots import make
        make(Path(options["shots"]), options.get("lang", ""))
        return 0

    folder = Path(options["data"]).resolve() if options.get("data") else system.data_folder()
    name = system.instance_name(folder)
    own = [] if folder == system.data_folder() else [f'"--data={folder}"']
    autostart = Autostart(system.own_command("--tray", *own), name)
    if "autostart" in options:
        autostart.set(options["autostart"] == "on")
        return 0

    saved = settings.load(folder / "settings.json")
    set_language(options.get("lang") or saved.language)
    from_source = not getattr(sys, "frozen", False)
    if from_source and not all(importlib.util.find_spec(library) for library in ("hid", "winrt")):
        user32.MessageBoxW(None, T("Не хватает библиотек. Запусти install.bat.", "The libraries are missing. Run install.bat."), NAME, WARNING)
        return 1
    single = SingleInstance(name)
    if not single.first:
        if "tray" not in options:
            show_running_copy(name)
        return 0

    shell32.SetCurrentProcessExplicitAppUserModelID(name)  # not grouped with other Python programs
    ctypes.windll.ole32.CoInitializeEx(None, 2)
    app = App(folder, name, options, saved, autostart)
    threading.excepthook = lambda failure: app.log(f"thread stopped: {failure.exc_type.__name__}: {failure.exc_value}")
    if "tray" not in options:
        app.window.show()
    from .win32 import pump
    pump(app.window.hwnd)
    app.stop()
    app.worker.join(2)
    return 0
