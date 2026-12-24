"""The window: a title, a few cards and a row of buttons, in the style of the Windows 11 Settings.

The texts are STATIC controls and the buttons are BUTTON controls that this module draws itself, so the
keyboard and screen readers work as in any Windows program. Sizes are for 100 % scaling, see s().
"""
import ctypes
from ctypes import byref, wintypes as w
from dataclasses import dataclass
from typing import Callable

from . import NAME, VERSION, gfx, system, tray
from .lang import T, language
from .win32 import (
    DRAWITEMSTRUCT, FONTENUMPROC, LOGFONTW, MONITORINFO, PAINTSTRUCT, WM_APP, WM_CHANGEUISTATE, WM_CLOSE, WM_COMMAND,
    WM_CONTEXTMENU, WM_CTLCOLORSTATIC, WM_DESTROY, WM_DEVICECHANGE, WM_DPICHANGED, WM_DRAWITEM, WM_ENDSESSION, WM_ERASEBKGND,
    WM_PAINT, WM_SETCURSOR, WM_SETFONT, WM_SETICON, WM_SETTINGCHANGE, WM_TIMER, WNDCLASSEXW, WNDPROC, Buffer, colorref,
    dwmapi, gdi32, high_word, low_word, module_handle, user32,
)

LIGHT = dict(bg=0xF3F3F3, card=0xFBFBFB, card_line=0xE5E5E5, divider=0xEAEAEA, text=0x1B1B1B, text2=0x616161,
             accent=0x4C4C4C, accent_hot=0x5A5A5A, accent_line=0x444444, on_accent=0xFFFFFF, link=0x3B3B3B,
             control=0xFFFFFF, control_line=0xD6D6D6, control_hot=0xF6F6F6, switch=0x868686,
             ok=0x0F7B0F, off=0x9A9A9A, bad=0xC42B1C)
DARK = dict(bg=0x202020, card=0x2B2B2B, card_line=0x1D1D1D, divider=0x3A3A3A, text=0xFFFFFF, text2=0xCFCFCF,
            accent=0xD6D6D6, accent_hot=0xC4C4C4, accent_line=0xDCDCDC, on_accent=0x000000, link=0xE6E6E6,
            control=0x353535, control_line=0x474747, control_hot=0x3E3E3E, switch=0x9F9F9F,
            ok=0x6CCB5F, off=0x8A8A8A, bad=0xFF99A4)
FONTS = {  # size, weight, the name in Windows 11, the name in Windows 10 (GDI cuts names to 31 characters)
    "title": (28, 600, "Segoe UI Variable Display Semib", "Segoe UI Semibold"),
    "head": (14, 600, "Segoe UI Variable Text Semibold", "Segoe UI Semibold"),
    "text": (14, 400, "Segoe UI Variable Text", "Segoe UI"),
    "small": (12, 400, "Segoe UI Variable Text", "Segoe UI"),
}
WIDTH, MARGIN, PADDING, GAP = 400, 20, 16, 12
STYLE = 0x00C00000 | 0x00080000 | 0x00020000 | 0x02000000  # WS_CAPTION, WS_SYSMENU, WS_MINIMIZEBOX, WS_CLIPCHILDREN
CHANGED, TRAY = WM_APP + 1, WM_APP + 2  # messages: the state changed, something happened to the tray icon
HOVER_TIMER, TRAY_TIMER = 1, 2
SHOW_MESSAGE = "HyperXMutePause.show"  # from a second copy to the first one
SW_HIDE, SW_SHOWNORMAL, SW_SHOWNOACTIVATE, SW_MINIMIZE = 0, 1, 4, 6


@dataclass
class Text:
    hwnd: int
    font: str
    color: str
    back: str
    text: str = ""


@dataclass
class Button:
    hwnd: int
    kind: str  # "accent", "button", "link", "choice" or "switch"
    back: str
    action: Callable[[], None]
    label: str = ""
    on: bool = False
    name: str = ""  # for screen readers


class Window:
    def __init__(self, app, class_name: str, dark: bool | None = None, off_screen: bool = False) -> None:
        self.app = app  # app.App: the settings, the state and what the buttons do
        self.dark = dark  # None: like Windows
        self.off_screen = off_screen  # for pictures: never on a monitor, never active
        self.texts: dict[str, Text] = {}
        self.buttons: dict[str, Button] = {}
        self.by_handle: dict[int, Text | Button] = {}
        self.fonts: dict[str, int] = {}
        self.brushes: dict[str, int] = {}
        self.icons: list[int] = []
        self.colors: dict[str, int] = {}
        self.cards: list[tuple[int, int, int, int]] = []
        self.lines: list[tuple[int, int, int]] = []
        self.dot = (0, 0)
        self.hot = 0
        self.page = None
        self.placed = False
        self.show_message = user32.RegisterWindowMessageW(SHOW_MESSAGE)
        self.taskbar_message = user32.RegisterWindowMessageW("TaskbarCreated")
        self.handlers = {
            WM_PAINT: self.on_paint, WM_ERASEBKGND: lambda *_: 1, WM_CTLCOLORSTATIC: self.on_text_color,
            WM_DRAWITEM: self.on_draw_button, WM_COMMAND: self.on_command, WM_SETCURSOR: self.on_cursor,
            WM_TIMER: self.on_timer, WM_CLOSE: self.on_close, WM_DESTROY: self.on_destroy, WM_ENDSESSION: self.on_end_session,
            WM_SETTINGCHANGE: self.on_setting_change, WM_DPICHANGED: self.on_dpi_change, WM_DEVICECHANGE: self.on_device_change,
            CHANGED: self.on_changed, TRAY: self.on_tray, self.show_message: self.on_show, self.taskbar_message: self.on_taskbar,
        }
        self.procedure = WNDPROC(self.on_message)  # kept for as long as Windows may call it
        user32.RegisterClassExW(byref(WNDCLASSEXW(
            cbSize=ctypes.sizeof(WNDCLASSEXW), lpfnWndProc=self.procedure, hInstance=module_handle(),
            hCursor=user32.LoadCursorW(None, 32512), lpszClassName=class_name)))
        owner = user32.CreateWindowExW(0, "STATIC", None, 0x80000000, 0, 0, 0, 0, None, None, None, None) if off_screen else None
        beyond = user32.GetSystemMetrics(76) + user32.GetSystemMetrics(78) + 100 if off_screen else 0  # to the right of all monitors
        self.hwnd = user32.CreateWindowExW(0x08000000 if off_screen else 0, class_name, NAME, STYLE,  # WS_EX_NOACTIVATE
                                           beyond, 0, WIDTH, WIDTH, owner, None, module_handle(), None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        for message in (self.show_message, self.taskbar_message):  # also if this program runs as administrator
            user32.ChangeWindowMessageFilterEx(self.hwnd, message, 1, None)
        user32.SendMessageW(self.hwnd, WM_CHANGEUISTATE, 3, 0)  # focus marks only after a key was pressed
        self.dpi = user32.GetDpiForWindow(self.hwnd)
        self.tray = tray.Tray(self.hwnd, TRAY)
        self.create_controls()
        self.set_theme()
        self.set_scale()
        self.refresh()

    # --- building ---

    def s(self, size: float) -> int:
        return round(size * self.dpi / 96)

    def create_controls(self) -> None:
        app = self.app
        for name, font, color, back in (
            ("title", "title", "text", "bg"), ("status", "text", "text2", "bg"),
            ("note_title", "head", "text", "card"), ("note", "small", "text2", "card"),
            ("microphone", "text", "text2", "card"), ("microphone_value", "text", "text", "card"),
            ("press", "text", "text2", "card"), ("press_time", "text", "text2", "card"), ("press_value", "text", "text", "card"),
            ("continue", "text", "text", "card"), ("continue_note", "small", "text2", "card"),
            ("autostart", "text", "text", "card"), ("autostart_note", "small", "text2", "card"),
            ("version", "small", "text2", "bg"),
        ):
            style = 0x80  # SS_NOPREFIX
            if name in ("microphone_value", "press_time"):
                style |= 0x02  # SS_RIGHT
            elif name == "press_value":
                style |= 0x4000  # SS_ENDELLIPSIS
            self.texts[name] = Text(self.child("STATIC", style), font, color, back)
        for name, kind, back, action in (
            ("note", "accent", "card", app.remove_old_version),
            ("continue", "switch", "card", app.switch_continue), ("autostart", "switch", "card", app.switch_autostart),
            ("en", "choice", "bg", lambda: app.choose_language("en")), ("ru", "choice", "bg", lambda: app.choose_language("ru")),
            ("log", "link", "bg", app.open_log), ("exit", "button", "bg", app.quit),
        ):
            self.buttons[name] = Button(self.child("BUTTON", 0x0B | 0x10000), kind, back, action)  # BS_OWNERDRAW, WS_TABSTOP
        self.by_handle = {item.hwnd: item for item in (*self.texts.values(), *self.buttons.values())}

    def child(self, kind: str, style: int) -> int:
        return user32.CreateWindowExW(0, kind, "", 0x40000000 | style, 0, 0, 0, 0, self.hwnd, None, module_handle(), None)  # WS_CHILD

    def set_theme(self) -> None:
        dark = system.apps_are_dark() if self.dark is None else self.dark
        colors = DARK if dark else LIGHT
        if colors is self.colors:
            return
        self.colors = colors
        for brush in self.brushes.values():
            gdi32.DeleteObject(brush)
        self.brushes = {name: gdi32.CreateSolidBrush(colorref(colors[name])) for name in ("bg", "card")}
        value = ctypes.c_int(dark)
        if dwmapi.DwmSetWindowAttribute(self.hwnd, 20, byref(value), 4):  # a dark title bar
            dwmapi.DwmSetWindowAttribute(self.hwnd, 19, byref(value), 4)  # its number before Windows 10 2004
        value = ctypes.c_int(colorref(colors["bg"]))
        dwmapi.DwmSetWindowAttribute(self.hwnd, 35, byref(value), 4)  # the title bar in the colour of the window (Windows 11)
        self.repaint()

    def set_scale(self) -> None:
        for font in self.fonts.values():
            gdi32.DeleteObject(font)
        column = 2 if has_font("Segoe UI Variable Text") else 3
        for name, item in FONTS.items():
            font = LOGFONTW(lfHeight=-self.s(item[0]), lfWeight=item[1], lfCharSet=1, lfFaceName=item[column])
            self.fonts[name] = gdi32.CreateFontIndirectW(byref(font))
        for text in self.texts.values():
            user32.SendMessageW(text.hwnd, WM_SETFONT, self.fonts[text.font], 0)
        before = self.icons
        self.icons = []
        for kind, metric in ((0, 49), (1, 11)):  # ICON_SMALL and SM_CXSMICON, ICON_BIG and SM_CXICON
            picture = gfx.app_icon(user32.GetSystemMetricsForDpi(metric, self.dpi))
            self.icons.append(picture.icon())
            picture.close()
            user32.SendMessageW(self.hwnd, WM_SETICON, kind, self.icons[-1])
        for icon in before:
            user32.DestroyIcon(icon)

    # --- content ---

    def refresh(self) -> None:
        """Shows the current state, the settings and the language."""
        page, settings = self.app.page(), self.app.settings
        on, off = T("Вкл", "On"), T("Выкл", "Off")
        self.page = page
        for name, label, is_on, title in (
            ("note", page.note_button, False, ""),
            ("continue", on if settings.continue_on_press else off, settings.continue_on_press,
             T("Продолжать следующим нажатием", "Continue on the next press")),
            ("autostart", on if self.app.autostart_on else off, self.app.autostart_on, T("Запускать вместе с Windows", "Start with Windows")),
            ("en", "EN", language() == "en", "English"), ("ru", "RU", language() == "ru", "Русский"),
            ("log", T("Открыть журнал", "Open log"), False, ""), ("exit", T("Выход", "Exit"), False, ""),
        ):
            button = self.buttons[name]
            spoken = f"{title}: {label}" if button.kind == "switch" else title or label
            if (label, is_on, spoken) != (button.label, button.on, button.name):
                button.label, button.on, button.name = label, is_on, spoken
                user32.SetWindowTextW(button.hwnd, spoken)
                user32.InvalidateRect(button.hwnd, None, False)
        self.layout()
        self.refresh_tray()

    def layout(self) -> None:
        s, page = self.s, self.page
        x, width = s(MARGIN), s(WIDTH) - 2 * s(MARGIN)
        inner, inside = x + s(PADDING), width - 2 * s(PADDING)
        cards, lines = [], []
        line = self.measure(" ", "text")[1]  # the height of a line of text

        y = s(12)
        y += self.put("title", page.title, x, y, width) + s(4)
        self.dot = x + s(4), y + line // 2 + s(1)
        y += self.put("status", page.status, x + s(16), y, width - s(16)) + s(18)

        for item in (self.texts["note_title"], self.texts["note"], self.buttons["note"]):
            user32.ShowWindow(item.hwnd, SW_SHOWNOACTIVATE if page.note else SW_HIDE)
        if page.note:
            top = y
            y += s(14)
            y += self.put("note_title", page.note_title, inner, y, inside) + s(4)
            y += self.put("note", page.note, inner, y, inside) + s(12)
            self.place("note", inner, y, inside, s(32))
            y += s(32) + s(PADDING)
            cards.append((x, top, width, y - top))
            y += s(GAP)

        top = y
        y += s(14)
        label = self.put_label("microphone", T("Микрофон", "Microphone"), inner, y)
        self.put("microphone_value", page.microphone, inner + label, y, inside - label, right=True)
        y += line + s(12)
        lines.append((inner, y, inside))
        y += s(12)
        label = self.put_label("press", T("Последнее нажатие", "Last press"), inner, y)
        self.put("press_time", page.press_time, inner + label, y, inside - label, right=True)
        y += line + s(3)
        self.put("press_value", page.press, inner, y, inside, one_line=True)
        y += line + s(14)
        cards.append((x, top, width, y - top))
        y += s(GAP)

        top = y
        switch = s(40) + s(12) + max(self.measure(text, "text")[0] for text in (T("Вкл", "On"), T("Выкл", "Off"))) + 2 * s(6)
        for name, title, note in (
            ("continue", T("Продолжать следующим нажатием", "Continue on the next press"),
             T("Если ничего не играет, кнопка снова включает плеер", "If nothing is playing, the button starts the player again")),
            ("autostart", T("Запускать вместе с Windows", "Start with Windows"),
             T("Без окна, только значок рядом с часами", "No window, only the icon near the clock")),
        ):
            if name == "autostart":
                lines.append((inner, y, inside))
            start = y
            y += s(12)
            y += self.put(name, title, inner, y, inside - switch + s(6)) + s(1)
            y += self.put(name + "_note", note, inner, y, inside - switch) + s(12)
            self.place(name, inner + inside - switch + s(6), start + (y - start - s(32)) // 2, switch, s(32))
        cards.append((x, top, width, y - top))
        y += s(16)

        bar = s(32)
        left = x
        for name in ("en", "ru"):
            self.place(name, left, y, s(38), bar)
            left += s(40)
        left += s(6)
        link = self.measure(self.buttons["log"].label, "text")[0] + 2 * s(6)
        self.place("log", left, y, link, bar)
        left += link + s(8)
        leave = max(s(72), self.measure(self.buttons["exit"].label, "text")[0] + 2 * s(16))
        self.place("exit", x + width - leave, y, leave, bar)
        small = self.measure(" ", "small")[1]
        self.put("version", f"v{VERSION}", left, y + (bar - small) // 2, x + width - leave - left - s(8))
        y += bar + s(18)

        self.cards, self.lines = cards, lines
        self.resize(s(WIDTH), y)
        user32.InvalidateRect(self.hwnd, None, False)

    def put(self, name: str, text: str, x: int, y: int, width: int, right: bool = False, one_line: bool = False) -> int:
        """Moves a text and gives it its words. Returns its height."""
        item = self.texts[name]
        needs, height = self.measure(" " if one_line else text or " ", item.font, width)
        if right:
            needs = min(width, needs + 2)
            x, width = x + width - needs, needs
        user32.SetWindowPos(item.hwnd, None, x, y, width, height, 0x0054)  # no change of order, no activation, visible
        if text != item.text:
            item.text = text
            user32.SetWindowTextW(item.hwnd, text)
        user32.InvalidateRect(item.hwnd, None, True)
        return height

    def put_label(self, name: str, text: str, x: int, y: int) -> int:
        """A label on the left of its value. Returns its width with the gap."""
        width = self.measure(text, "text")[0] + 2
        self.put(name, text, x, y, width)
        return width + self.s(12)

    def place(self, name: str, x: int, y: int, width: int, height: int) -> None:
        user32.SetWindowPos(self.buttons[name].hwnd, None, x, y, width, height, 0x0054)

    def measure(self, text: str, font: str, width: int = 100_000) -> tuple[int, int]:
        dc = user32.GetDC(None)
        before = gdi32.SelectObject(dc, self.fonts[font])
        area = w.RECT(0, 0, width, 0)
        user32.DrawTextW(dc, text, -1, byref(area), 0x0C10)  # DT_CALCRECT, DT_NOPREFIX, DT_WORDBREAK
        gdi32.SelectObject(dc, before)
        user32.ReleaseDC(None, dc)
        return area.right, area.bottom

    def resize(self, width: int, height: int) -> None:
        """The size of the inner part. The first time also the place: the middle of the monitor with the mouse."""
        frame = w.RECT(0, 0, width, height)
        user32.AdjustWindowRectExForDpi(byref(frame), STYLE, False, 0, self.dpi)
        width, height = frame.right - frame.left, frame.bottom - frame.top
        x = y = 0
        if not self.placed and not self.off_screen:
            mouse, monitor = w.POINT(), MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
            user32.GetCursorPos(byref(mouse))
            user32.GetMonitorInfoW(user32.MonitorFromPoint(mouse, 1), byref(monitor))
            x = (monitor.rcWork.left + monitor.rcWork.right - width) // 2
            y = (monitor.rcWork.top + monitor.rcWork.bottom - height) // 2
        move = 0 if x or y else 0x0002  # SWP_NOMOVE
        self.placed = True
        user32.SetWindowPos(self.hwnd, None, x, y, width, height, 0x0014 | move)

    def repaint(self) -> None:
        user32.InvalidateRect(self.hwnd, None, False)
        for handle in self.by_handle:
            user32.InvalidateRect(handle, None, True)

    def refresh_tray(self) -> None:
        if self.off_screen:
            return
        if not self.tray.show(self.page.tip, self.page.dot == "ok", self.dpi):
            user32.SetTimer(self.hwnd, TRAY_TIMER, 2000, None)  # no taskbar yet: try again

    # --- drawing ---

    def on_paint(self, hwnd, *_) -> int:
        paint, area = PAINTSTRUCT(), w.RECT()
        target = user32.BeginPaint(hwnd, byref(paint))
        user32.GetClientRect(hwnd, byref(area))
        colors, thin = self.colors, max(1, self.s(1))
        with Buffer(target, area.right, area.bottom) as buffer:
            user32.FillRect(buffer.dc, byref(area), self.brushes["bg"])
            with gfx.Canvas(buffer.dc) as canvas:
                for card in self.cards:
                    canvas.box(*card, self.s(6), colors["card"], colors["card_line"], thin)
                for x, y, width in self.lines:
                    canvas.box(x, y, width, thin, 0, colors["divider"])
                if self.page:
                    canvas.dot(*self.dot, self.s(8), colors[self.page.dot])
        user32.EndPaint(hwnd, byref(paint))
        return 0

    def on_text_color(self, _, dc, handle):
        text = self.by_handle.get(handle)
        if not isinstance(text, Text):
            return None
        gdi32.SetTextColor(dc, colorref(self.colors[text.color]))
        gdi32.SetBkColor(dc, colorref(self.colors[text.back]))
        return self.brushes[text.back]

    def on_draw_button(self, _, __, address) -> int | None:
        item = ctypes.cast(address, ctypes.POINTER(DRAWITEMSTRUCT)).contents
        button = self.by_handle.get(item.hwndItem)
        if not isinstance(button, Button):
            return None
        area, colors, s = item.rcItem, self.colors, self.s
        width, height, thin = area.right, area.bottom, max(1, s(1))
        hot, down = self.hot == button.hwnd, bool(item.itemState & 0x0001)
        marked = item.itemState & 0x0010 and not item.itemState & 0x0200  # has the focus, and focus marks are on
        with Buffer(item.hDC, width, height) as buffer:
            user32.FillRect(buffer.dc, byref(area), self.brushes[button.back])
            color, words, align = colors["text"], w.RECT(0, 0, width, height), 0x01  # DT_CENTER
            with gfx.Canvas(buffer.dc) as canvas:
                if button.kind == "accent":
                    canvas.box(0, 0, width, height, s(4), colors["accent_hot" if hot or down else "accent"], colors["accent_line"], thin)
                    color = colors["on_accent"]
                elif button.kind == "button" or button.kind == "choice" and button.on:
                    canvas.box(0, 0, width, height, s(4), colors["control_hot" if hot or down else "control"], colors["control_line"], thin)
                elif button.kind == "choice":
                    color = colors["text" if hot or down else "text2"]
                elif button.kind == "link":
                    color = colors["text2" if down else "link"]
                elif button.kind == "switch":
                    self.draw_switch(canvas, button, width, height, hot)
                    words.right, align = width - s(6) - s(40) - s(12), 0x02  # DT_RIGHT
                if marked:
                    canvas.box(0, 0, width, height, s(4), line=colors["text"], thick=max(2, s(2)))
            before = gdi32.SelectObject(buffer.dc, self.fonts["text"])
            gdi32.SetTextColor(buffer.dc, colorref(color))
            user32.DrawTextW(buffer.dc, button.label, -1, byref(words), 0x0824 | align)  # NOPREFIX, SINGLELINE, VCENTER
            gdi32.SelectObject(buffer.dc, before)
            if button.kind == "link" and hot:
                length, tall = self.measure(button.label, "text")
                with gfx.Canvas(buffer.dc) as canvas:
                    canvas.box((width - length) // 2, (height + tall) // 2 - thin, length, thin, 0, color)
        return 1

    def draw_switch(self, canvas, button: Button, width: int, height: int, hot: bool) -> None:
        s, colors = self.s, self.colors
        long, tall = s(40), s(20)
        x, y = width - s(6) - long, (height - tall) // 2
        knob = s(14) if hot else s(12)
        if button.on:
            canvas.box(x, y, long, tall, tall / 2, colors["accent_hot" if hot else "accent"])
            canvas.dot(x + long - tall / 2, y + tall / 2, knob, colors["on_accent"])
        else:
            canvas.box(x, y, long, tall, tall / 2, colors["control_hot"] if hot else None, colors["switch"], max(1, s(1)))
            canvas.dot(x + tall / 2, y + tall / 2, knob, colors["text2"])

    # --- messages ---

    def on_message(self, hwnd, message, wparam, lparam) -> int:
        try:
            handler = self.handlers.get(message)
            result = handler(hwnd, wparam, lparam) if handler else None
        except Exception:
            self.app.log.error("window error")
            result = None
        return user32.DefWindowProcW(hwnd, message, wparam, lparam) if result is None else result

    def on_command(self, _, wparam, handle):
        if not handle and low_word(wparam) == 1:  # Enter
            handle = user32.GetFocus()
        elif high_word(wparam) not in (0, 5):  # BN_CLICKED, BN_DOUBLECLICKED
            return None
        button = self.by_handle.get(handle)
        if isinstance(button, Button):
            button.action()
        return 0

    def on_cursor(self, _, handle, __):
        button = self.by_handle.get(handle)
        self.set_hot(handle if isinstance(button, Button) else 0)
        if isinstance(button, Button) and button.kind == "link":
            user32.SetCursor(user32.LoadCursorW(None, 32649))  # a hand
            return 1
        return None

    def set_hot(self, handle: int) -> None:
        if handle == self.hot:
            return
        before, self.hot = self.hot, handle
        for changed in (before, handle):
            if changed:
                user32.InvalidateRect(changed, None, False)
        if handle:
            user32.SetTimer(self.hwnd, HOVER_TIMER, 100, None)  # Windows does not say when the mouse leaves
        else:
            user32.KillTimer(self.hwnd, HOVER_TIMER)

    def on_timer(self, _, timer, __) -> int:
        if timer == HOVER_TIMER:
            mouse = w.POINT()
            user32.GetCursorPos(byref(mouse))
            if user32.WindowFromPoint(mouse) != self.hot:
                self.set_hot(0)
        elif timer == TRAY_TIMER:
            user32.KillTimer(self.hwnd, TRAY_TIMER)
            self.refresh_tray()
        return 0

    def on_changed(self, *_) -> int:
        if self.app.page() != self.page:
            self.refresh()
        return 0

    def on_setting_change(self, *_) -> None:
        self.set_theme()
        if self.page:
            self.refresh_tray()

    def on_dpi_change(self, _, wparam, address) -> int:
        self.dpi = low_word(wparam)
        place = ctypes.cast(address, ctypes.POINTER(w.RECT)).contents
        user32.SetWindowPos(self.hwnd, None, place.left, place.top, 0, 0, 0x0015)
        self.set_scale()
        self.layout()
        self.repaint()
        return 0

    def on_device_change(self, _, event, __) -> None:
        if event == 7:  # DBT_DEVNODES_CHANGED
            self.app.devices_changed()

    def on_tray(self, _, position, event) -> int:
        event = low_word(event)
        if event in (tray.SELECT, tray.KEY_SELECT):
            self.show()
        elif event == WM_CONTEXTMENU:
            chosen = self.tray.menu(position)
            if chosen == tray.OPEN:
                self.show()
            elif chosen == tray.LOG:
                self.app.open_log()
            elif chosen == tray.EXIT:
                self.app.quit()
        return 0

    def on_show(self, *_) -> int:
        self.show()
        return 0

    def on_taskbar(self, *_) -> int:
        self.tray.again()
        self.refresh_tray()
        return 0

    def on_close(self, *_) -> int:
        if self.tray.added:
            user32.ShowWindow(self.hwnd, SW_HIDE)
            self.app.window_hidden()
        else:  # without the icon a hidden window could not be brought back
            user32.ShowWindow(self.hwnd, SW_MINIMIZE)
        return 0

    def on_end_session(self, _, ending, __) -> int:
        if ending:  # Windows shuts down: leave at once, the .exe still has to delete its temporary folder
            self.app.quit()
        return 0

    def on_destroy(self, *_) -> int:
        self.tray.remove()
        user32.PostQuitMessage(0)
        return 0

    # --- for the rest of the program ---

    def show(self) -> None:
        self.app.window_shown()
        self.refresh()
        if user32.IsWindowVisible(self.hwnd):
            user32.ShowWindow(self.hwnd, SW_SHOWNORMAL)  # it may be minimized
        else:
            self.appear(SW_SHOWNORMAL)
        user32.SetForegroundWindow(self.hwnd)

    def appear(self, how: int) -> None:
        """Shows the hidden window only when all of it is painted, so that no half-empty window flashes up."""
        cloak = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(self.hwnd, 13, byref(cloak), 4)
        try:
            user32.ShowWindow(self.hwnd, how)
            user32.RedrawWindow(self.hwnd, None, None, 0x0181)  # everything, with the children, right now
            dwmapi.DwmFlush()  # until Windows has it all
        finally:
            cloak.value = 0
            dwmapi.DwmSetWindowAttribute(self.hwnd, 13, byref(cloak), 4)

    def post_changed(self) -> None:
        """Called from the other thread."""
        user32.PostMessageW(self.hwnd, CHANGED, 0, 0)

    def close(self) -> None:
        user32.DestroyWindow(self.hwnd)


def has_font(name: str) -> bool:
    found = []
    font = LOGFONTW(lfCharSet=1, lfFaceName=name)
    dc = user32.GetDC(None)
    gdi32.EnumFontFamiliesExW(dc, byref(font), FONTENUMPROC(lambda *_: found.append(1) or 0), 0, 0)
    user32.ReleaseDC(None, dc)
    return bool(found)
