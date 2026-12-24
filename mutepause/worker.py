"""The background thread: the receiver, the presses, and whether the old version is running."""
import threading
import time
from dataclasses import dataclass, replace

from . import headset, system, view
from .headset import Headset, Press
from .lang import T

OLD_VERSION_S = 5.0  # how often to look for the old version
RECONNECT_S = 2.0
NO_RECEIVER_S = 10.0  # Windows reports a new device at once, this is only a safety net


@dataclass(frozen=True)
class State:
    """Everything the window shows, except the settings."""
    receiver: bool | None = None  # None: not looked yet
    blocked: bool = False  # the receiver is there, but does not open
    other: str = ""  # another HyperX headset that was seen instead
    connected: bool | None = None
    battery: int | None = None
    muted: bool | None = None
    press: Press | None = None
    old_running: bool = False
    old_task: bool = False


class Worker(threading.Thread):
    """Runs the receiver. Also the "host" of Headset: the settings go in, the results come out."""

    def __init__(self, settings, log, media, old, notify, dry_run: bool = False, devices=headset) -> None:
        super().__init__(name="worker", daemon=True)
        self.settings = settings
        self.log = log
        self.media = media
        self.old = old
        self.notify = notify  # called from this thread after every change of the state
        self.dry_run = dry_run
        self.devices = devices
        self.state = State()
        self.stopping = False
        self.wake = threading.Event()  # devices changed, or it is time to stop
        self.old_due = 0.0
        self.old_known = False
        self.new_devices = True

    # --- for the window ---

    def devices_changed(self) -> None:
        self.new_devices = True
        self.wake.set()

    def look_again(self) -> None:
        """After the old version was removed."""
        self.old_known = False
        self.old_due = 0.0
        self.wake.set()

    def stop(self) -> None:
        self.stopping = True
        self.wake.set()

    # --- the host of Headset ---

    @property
    def passive(self) -> bool:
        return self.dry_run or self.state.old_running

    @property
    def continue_on_press(self) -> bool:
        return self.settings.continue_on_press

    def update(self, **changes) -> None:
        state = replace(self.state, **changes)
        if state != self.state:
            self.state = state
            self.notify()

    def before_press(self) -> None:
        self.look_for_old_version(time.monotonic())

    def press_done(self, press: Press) -> None:
        press.names = tuple(system.app_name(app) for app in press.apps)
        self.log(view.press_for_log(press))
        self.update(press=replace(press, probes=[]))

    # --- the thread ---

    def look_for_old_version(self, now: float) -> None:
        self.old_due = now + OLD_VERSION_S
        try:
            running = bool(self.old.running())
            if self.old_known and running == self.state.old_running:
                return
            task = self.old.has_task()
            self.old_known = True
        except Exception:
            self.log.error("old version check failed")
            return
        if running:
            self.log(T("работает старая версия (скрипт): только смотрю, паузу ставит она",
                       "the old version (a script) is running: only watching, it does the pausing"))
        elif self.state.old_running:
            self.log(T("старая версия закрыта: дальше работаю сам", "the old version is closed: working again"))
        elif task:
            self.log(T("осталось задание старой версии", "a scheduled task of the old version is left"))
        self.update(old_running=running, old_task=task)

    def check_old_version(self) -> None:
        now = time.monotonic()
        if now >= self.old_due:
            self.look_for_old_version(now)

    def rest(self, longest: float) -> None:
        self.wake.wait(longest)
        self.wake.clear()

    def look_at_players(self) -> None:
        try:
            players = ", ".join(self.media.look()) or T("нет", "none")
            self.log(T(f"плееры сейчас: {players}", f"players now: {players}"))
        except Exception:
            self.log.error(T("Windows не даёт управлять плеерами", "Windows does not let programs control the players"))

    def run(self) -> None:
        self.look_for_old_version(time.monotonic())
        self.look_at_players()
        while not self.stopping:
            try:
                self.session()
            except OSError as error:  # unplugged
                self.log(T(f"связь с приёмником потеряна ({error})", f"lost the receiver ({error})"))
                self.update(connected=None, battery=None, muted=None)
                self.rest(RECONNECT_S)
            except Exception:  # must not stop the program: write it down and start again
                self.log.error(T("неожиданная ошибка", "unexpected error"))
                self.rest(RECONNECT_S)

    def session(self) -> None:
        """From finding the receiver until it goes away."""
        self.check_old_version()
        found = self.devices.find()
        if found is None:
            if self.new_devices or self.state.receiver is not False:
                self.new_devices = False
                other = self.devices.other_headset()
                if self.state.receiver is not False or other != self.state.other:
                    self.log(T("приёмник не найден", "receiver not found") + (f"; {other}" if other else ""))
                self.update(receiver=False, blocked=False, other=other, connected=None, battery=None, muted=None)
            self.rest(NO_RECEIVER_S)
            return
        model, path = found
        try:
            device = self.devices.open_device(path)
        except OSError as error:
            if not self.state.blocked:
                self.log(T(f"приёмник не открывается ({error})", f"the receiver does not open ({error})"))
            self.update(receiver=True, blocked=True, other="", connected=None, battery=None, muted=None)
            self.rest(RECONNECT_S)
            return
        try:
            self.log(T(f"приёмник найден: {model.name}", f"receiver found: {model.name}"))
            self.update(receiver=True, blocked=False, other="", connected=None)
            unit = Headset(device, model, self.media, self)
            while not self.stopping:
                self.check_old_version()
                unit.tick()
        finally:
            device.close()
