"""The icon near the clock, its menu and its one-time hint."""
import ctypes

from . import NAME, gfx, system
from .lang import T
from .win32 import NOTIFYICONDATAW, signed_word, low_word, high_word, user32, shell32

ADD, MODIFY, DELETE, SET_VERSION = 0, 1, 2, 4
MESSAGE, ICON, TIP, INFO, SHOW_TIP = 0x01, 0x02, 0x04, 0x10, 0x80
SELECT, KEY_SELECT = 0x400, 0x401  # events of version 4

OPEN, LOG, EXIT = 1, 2, 3


class Tray:
    def __init__(self, window: int, message: int) -> None:
        self.window, self.message = window, message
        self.added = False
        self.icon = None
        self.look = None  # what the icon was drawn for
        self.tip = ""
        try:  # menus follow the dark theme of Windows. These two functions have numbers, but no names.
            uxtheme = ctypes.WinDLL("uxtheme")
            uxtheme[135](1)
            uxtheme[136]()
        except (AttributeError, OSError):
            pass

    def _data(self, flags: int) -> NOTIFYICONDATAW:
        return NOTIFYICONDATAW(cbSize=ctypes.sizeof(NOTIFYICONDATAW), hWnd=self.window, uID=1, uFlags=flags,
                               uCallbackMessage=self.message, hIcon=self.icon, szTip=self.tip)

    def show(self, tip: str, bright: bool, dpi: int) -> bool:
        """Adds or changes the icon. False if there is no taskbar yet, for example right after signing in."""
        size = user32.GetSystemMetricsForDpi(49, dpi)  # SM_CXSMICON
        look = size, system.taskbar_is_dark(), bright
        if self.added and (look, tip) == (self.look, self.tip):
            return True
        if look != self.look:
            before, picture = self.icon, gfx.tray_icon(*look)
            self.icon, self.look = picture.icon(), look
            picture.close()
        else:
            before = None
        self.tip = tip
        data = self._data(MESSAGE | ICON | TIP | SHOW_TIP)
        if self.added:
            self.added = bool(shell32.Shell_NotifyIconW(MODIFY, ctypes.byref(data)))
        if not self.added:
            self.added = bool(shell32.Shell_NotifyIconW(ADD, ctypes.byref(data)))
            data.uVersion = 4
            shell32.Shell_NotifyIconW(SET_VERSION, ctypes.byref(data))
        if before:
            user32.DestroyIcon(before)
        return self.added

    def again(self) -> None:
        """Explorer was restarted: the icon is gone."""
        self.added = False

    def hint(self, text: str) -> None:
        data = self._data(INFO)
        data.szInfoTitle, data.szInfo, data.dwInfoFlags = NAME, text, 0x01  # NIIF_INFO
        shell32.Shell_NotifyIconW(MODIFY, ctypes.byref(data))

    def remove(self) -> None:
        if self.added:
            shell32.Shell_NotifyIconW(DELETE, ctypes.byref(self._data(0)))
            self.added = False

    def menu(self, position: int) -> int:
        """Shows the menu at the point from the message of the icon. Returns OPEN, LOG, EXIT or 0."""
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, 0, OPEN, T("Открыть", "Open"))
        user32.AppendMenuW(menu, 0, LOG, T("Открыть журнал", "Open log"))
        user32.AppendMenuW(menu, 0x800, 0, None)  # a line
        user32.AppendMenuW(menu, 0, EXIT, T("Выход", "Exit"))
        user32.SetForegroundWindow(self.window)  # or a click next to the menu would not close it
        chosen = user32.TrackPopupMenuEx(menu, 0x0002 | 0x0080 | 0x0100, signed_word(low_word(position)),
                                         signed_word(high_word(position)), self.window, None)
        user32.PostMessageW(self.window, 0, 0, 0)
        user32.DestroyMenu(menu)
        return chosen
