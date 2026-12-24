"""Pictures of the window for the README, with made-up data. The window is real, but it never appears on a monitor."""
import ctypes
import time
from ctypes import byref, wintypes as w
from datetime import datetime
from pathlib import Path

from . import NAME, gfx, headset, player, view
from .headset import Press
from .lang import LANGUAGES, set_language
from .settings import Settings
from .win32 import Buffer, dwmapi, gdi32, user32
from .window import SW_HIDE, SW_SHOWNOACTIVATE, Window
from .worker import State


def press(hour: int, minute: int, second: int, muted: bool, result: str, *names: str) -> Press:
    return Press(0, datetime(2026, 1, 15, hour, minute, second), "", muted, result, names=names)


PAUSED = press(21, 14, 32, True, player.PAUSED, "Spotify")
CONTINUED = press(21, 15, 6, False, player.RESUMED, "Microsoft Edge")
SCENES = {  # name: (state, dark, "Start with Windows")
    "paused": (State(True, connected=True, battery=64, muted=True, press=PAUSED), True, True),
    "continued": (State(True, connected=True, battery=64, muted=False, press=CONTINUED), False, True),
    "off": (State(True, connected=False, press=press(20, 2, 47, True, headset.ROLLED_BACK, "Spotify")), False, True),
    "not-found": (State(False, other="HyperX Cloud II Wireless (0951:1718)"), True, False),
    "old-version": (State(True, connected=True, battery=64, muted=True, press=press(21, 14, 32, True, headset.WATCHED),
                          old_running=True, old_task=True), False, False),
}


class MadeUp:
    """Stands in for app.App. The buttons do nothing."""

    def __init__(self) -> None:
        self.settings = Settings()
        self.state = State()
        self.autostart_on = False
        self.problems: list[str] = []
        self.log = self
        self.remove_old_version = self.switch_continue = self.switch_autostart = self.open_log = self.quit = lambda: None

    def page(self):
        return view.describe(self.state)

    def choose_language(self, code: str) -> None:
        set_language(code)

    def error(self, text: str) -> None:
        import traceback
        self.problems.append(f"{text}\n{traceback.format_exc()}")


def settle(seconds: float = 0.15) -> None:
    """Lets the window paint itself."""
    message, end = w.MSG(), time.monotonic() + seconds
    while time.monotonic() < end:
        while user32.PeekMessageW(byref(message), None, 0, 0, 1):
            user32.TranslateMessage(byref(message))
            user32.DispatchMessageW(byref(message))
        time.sleep(0.01)


def save(window: Window, path: Path) -> None:
    whole, seen, inside, corner = w.RECT(), w.RECT(), w.RECT(), w.POINT()
    user32.GetWindowRect(window.hwnd, byref(whole))
    dwmapi.DwmGetWindowAttribute(w.HWND(window.hwnd), 9, byref(seen), ctypes.sizeof(seen))  # without the invisible border
    seen = w.RECT(seen.left + 1, seen.top + 1, seen.right - 1, seen.bottom - 1)  # and without the line around it
    screen = user32.GetDC(None)
    with Buffer(screen, whole.right - whole.left, whole.bottom - whole.top, copy=False) as all_of_it:
        user32.PrintWindow(window.hwnd, all_of_it.dc, 2)  # PW_RENDERFULLCONTENT: with the title bar
        # It also makes the window paint itself again and can catch it half done, so the inside comes from the window
        user32.RedrawWindow(window.hwnd, None, None, 0x0181)
        user32.GetClientRect(window.hwnd, byref(inside))
        user32.ClientToScreen(window.hwnd, byref(corner))
        own = user32.GetDC(window.hwnd)
        gdi32.BitBlt(all_of_it.dc, corner.x - whole.left, corner.y - whole.top, inside.right, inside.bottom, own, 0, 0, 0x00CC0020)
        user32.ReleaseDC(window.hwnd, own)
        width, height = seen.right - seen.left, seen.bottom - seen.top
        with Buffer(screen, width, height, copy=False) as part:
            gdi32.BitBlt(part.dc, 0, 0, width, height, all_of_it.dc, seen.left - whole.left, seen.top - whole.top, 0x00CC0020)
            gdi32.SelectObject(part.dc, part.before)
            gfx.save_gdi_bitmap(part.bitmap, path)
    user32.ReleaseDC(None, screen)


def make(folder: Path, only: str = "") -> None:
    app = MadeUp()
    window = Window(app, NAME + "-shots", off_screen=True)
    for code in [only] if only in LANGUAGES else LANGUAGES:
        (folder / code).mkdir(parents=True, exist_ok=True)
        set_language(code)
        for name, (app.state, window.dark, app.autostart_on) in SCENES.items():
            user32.ShowWindow(window.hwnd, SW_HIDE)
            window.set_theme()
            window.refresh()
            window.appear(SW_SHOWNOACTIVATE)
            settle()
            save(window, folder / code / f"{name}.png")
    window.close()
    if app.problems:
        (folder / "problems.txt").write_text("\n".join(app.problems), encoding="utf-8")
