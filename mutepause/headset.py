"""The headset: its USB receiver, its signals, and what a press of the mute button does.

Every press, muting or unmuting:
- if something is playing, it is paused at once;
- if nothing is playing, the current player continues after CONFIRM_AT_S, but only if the headset is
  certainly there: connected for at least STABLE_S before the press and still answering after it;
- if the headset goes away within ROLLBACK_S after that, the player is paused again.

Why the checks: a headset that is switched off (also by itself) or on sends the same signal as the
button, and without the checks a video could start on its own. The check is a question about the
battery: a headset that is on answers within a few milliseconds, one that is off or asleep does not.
"""
import math
import time
from dataclasses import dataclass, field
from datetime import datetime

from . import player
from .lang import T, seconds


@dataclass(frozen=True)
class Model:
    """A headset this program knows. hid_listen.py helps to find the numbers of another one, see README."""
    name: str
    vid: int
    pid: int
    usage_page: int  # the HID channel that carries the signals of the headset
    mute_report: bytes  # the start of the mute button's signal; the next byte is 1 = muted, 0 = on
    battery_query: bytes  # a question that a headset answers only while it is on
    battery_reply: bytes  # the start of the answer
    battery_at: int  # which byte of the answer is the charge, 1 to 100

    def battery(self, data: bytes | None) -> int | None:
        """The charge from an answer, or None if the headset is not there."""
        if data and data.startswith(self.battery_reply) and len(data) > self.battery_at:
            charge = data[self.battery_at]
            return charge if 1 <= charge <= 100 else None
        return None


MODELS = (
    Model("HyperX Cloud III Wireless", 0x03F0, 0x05B7, 0xFF13,
          mute_report=b"\x66\x0A",
          battery_query=b"\x66\x89" + bytes(60),  # 62 bytes, the size of the receiver's output report
          battery_reply=b"\x66\x89", battery_at=4),
)

POLL_S = 2.0  # how often to ask the headset whether it is there
REPLY_TIMEOUT_S = 0.25  # a headset that is on answers within 2 to 4 ms
STABLE_S = 6.0  # continue only if the headset was connected for this long before the press
CONFIRM_AT_S = 0.3  # and answered every time until this moment after the press
ROLLBACK_S = 4.0  # if the headset goes away this soon after a continue, pause again
# questions after every press: those up to CONFIRM_AT_S decide whether to continue,
# the later ones are for the rollback and the log
PROBES_S = (0.05, 0.15, CONFIRM_AT_S, 0.6, 1.0, 2.0, 3.0, ROLLBACK_S)
MAX_WAIT_S = 0.5  # the longest wait for a signal, so that the program can stop or change its mind
SILENT_S = 5.0  # while only watching: no answers to the old version for this long = the headset is off
ASLEEP_S = 10.0  # no step for this long: the PC was asleep, start from the beginning

# what came out of a press, together with the outcomes in player.py
CHECKING = "checking"
SWITCHED_OFF = "continue is switched off"
REPEATED = "pressed again during the check"
NOT_CONNECTED = "headset not connected"
JUST_CONNECTED = "headset just connected"
GOING_OFF = "headset going off"
ROLLED_BACK = "rolled back"
WATCHED = "only watched"


@dataclass
class Press:
    t: float  # time.monotonic()
    at: datetime
    raw: str
    muted: bool
    result: str = CHECKING
    apps: tuple[str, ...] = ()
    names: tuple[str, ...] = ()  # the same players as people know them
    detail: str = ""
    after: float = 0.0  # seconds that belong to the result
    probes: list[tuple[float, bool]] = field(default_factory=list)  # (seconds after the press, answered)


@dataclass
class Probe:
    due: float
    press: Press
    offset: float


@dataclass
class Query:
    sent: float
    probe: Probe | None


def hex_bytes(data: bytes, count: int = 8) -> str:
    return " ".join(f"{byte:02X}" for byte in data[:count])


def find() -> tuple[Model, bytes] | None:
    """The first known receiver and the path of its signal channel."""
    import hid
    for model in MODELS:
        for info in hid.enumerate(model.vid, model.pid):
            if info["usage_page"] == model.usage_page:
                return model, info["path"]
    return None


def open_device(path: bytes):
    import hid
    device = hid.device()
    device.open_path(path)
    return device


def other_headset() -> str:
    """Another HyperX device, to say in the window that it is not supported. Mice and keyboards do not count."""
    import hid
    names, not_headsets = {}, set()
    for info in hid.enumerate():
        key = info["vendor_id"], info["product_id"]
        name = (info["product_string"] or "").strip()
        if info["usage_page"] == 1 and info["usage"] in (2, 6):  # a mouse, a keyboard
            not_headsets.add(key)
        if "hyperx" in f"{info['manufacturer_string']} {name}".lower():
            names[key] = name or "HyperX"
    for key, name in names.items():
        if key not in not_headsets:
            return f"{name} ({key[0]:04X}:{key[1]:04X})"
    return ""


class Headset:
    """Reads the signals of one receiver and keeps track of whether the headset is there."""

    def __init__(self, device, model: Model, media, host, clock=time.monotonic) -> None:
        self.device = device
        self.model = model
        self.media = media  # player.Player
        self.host = host  # worker.Worker: settings, the log, and where the results go
        self.clock = clock
        self.connected: bool | None = None
        self.since = clock()  # when the connection last changed
        self.next_poll = self.since
        self.query: Query | None = None  # the question that waits for an answer
        self.missed: float | None = None  # when the first question without an answer was asked
        self.probes: list[Probe] = []
        self.pending: Press | None = None  # waits for the check before "continue"
        self.resumed: Press | None = None  # a press that continued a player, for the rollback
        self.ticked = self.heard = self.since

    # --- one step ---

    def tick(self) -> None:
        """Asks the headset if it is time to, then waits for a signal until something else is due."""
        now = self.clock()
        if now - self.ticked > ASLEEP_S:
            self.forget(now)
        self.ticked = now
        until = self.only_watch(now) if self.host.passive else self.ask(now)
        wait = min(max(until - now, 0.0), MAX_WAIT_S)
        data = self.device.read(64, timeout_ms=max(1, math.ceil(wait * 1000)))
        if data:
            self.on_report(bytes(data))
        if self.query is not None and self.clock() - self.query.sent >= REPLY_TIMEOUT_S:
            self.finish_query(None)

    def ask(self, now: float) -> float:
        """Sends a question if one is due. Returns the time of the next thing to do."""
        if self.query is None:
            probe = self.probes.pop(0) if self.probes and self.probes[0].due <= now else None
            if probe or now >= self.next_poll:
                self.device.write(self.model.battery_query)
                self.query = Query(now, probe)
        if self.query is not None:
            return self.query.sent + REPLY_TIMEOUT_S
        return min([self.next_poll, *(probe.due for probe in self.probes[:1])])

    def only_watch(self, now: float) -> float:
        """The old version is at work (or this is a dry run): send nothing, listen to its answers."""
        self.drop_plans()
        self.next_poll = now
        if self.connected is not False and now - self.heard > SILENT_S:
            self.set_connected(False, None, None, now)
        return now + MAX_WAIT_S

    def forget(self, now: float) -> None:
        self.drop_plans()
        self.since = self.next_poll = self.heard = now
        if self.connected:
            self.connected = None
            self.host.update(connected=None, battery=None, muted=None)

    def drop_plans(self) -> None:
        self.query = self.missed = self.pending = self.resumed = None
        self.probes.clear()

    # --- is the headset there ---

    def finish_query(self, reply: bytes | None) -> None:
        query, self.query = self.query, None
        battery = self.model.battery(reply)
        answered = battery is not None
        if answered:
            self.set_connected(True, battery, reply, query.sent)
        elif reply is None and self.connected and self.missed is None:
            self.missed = query.sent  # a headset that is on can lose one answer: ask again at once
        else:
            self.set_connected(False, None, reply, query.sent if self.missed is None else self.missed)
        self.next_poll = self.clock() + (POLL_S if self.missed is None else 0)
        if query.probe is not None:
            self.finish_probe(query.probe, query.sent, answered)

    def finish_probe(self, probe: Probe, sent: float, answered: bool) -> None:
        press = probe.press
        press.probes.append((sent - press.t, answered))
        if press is self.pending:
            if not answered:
                self.pending = None
                self.done(press, GOING_OFF, after=sent - press.t)
            elif probe.offset == CONFIRM_AT_S:
                self.pending = None
                outcome = self.media.resume_current()
                if outcome.kind == player.RESUMED:
                    self.resumed = press
                self.done(press, outcome.kind, outcome.apps, outcome.detail)
        if probe.offset == PROBES_S[-1]:
            answers = ", ".join(f"+{seconds(after, 2)} {T('да', 'yes') if ok else T('нет', 'no')}"
                                for after, ok in press.probes)
            self.host.log(T(f"связь после сигнала [{press.raw}]: {answers}",
                            f"answers after the signal [{press.raw}]: {answers}"))

    def set_connected(self, connected: bool, battery: int | None, reply: bytes | None, when: float) -> None:
        self.missed = None
        if connected == self.connected:
            self.host.update(battery=battery)
            return
        self.connected, self.since = connected, self.clock()
        raw = f" [{hex_bytes(reply)}]" if reply else ""
        if connected:
            self.host.log(T(f"наушники на связи, заряд {battery}%{raw}",
                            f"headset connected, battery {battery}%{raw}"))
            self.host.update(connected=True, battery=battery)
            return
        self.host.log(T("наушники не отвечают: выключены или спят", "headset does not answer: off or asleep") + raw)
        self.host.update(connected=False, battery=None, muted=None)
        press, self.resumed = self.resumed, None
        # the last question is sent at ROLLBACK_S or a moment later, it counts too
        if press is not None and when - press.t <= ROLLBACK_S + MAX_WAIT_S:
            self.media.pause_playing()  # that "press" was the headset being switched off
            self.done(press, ROLLED_BACK, after=when - press.t)

    def connected_for(self) -> float:
        return self.clock() - self.since if self.connected else 0.0

    # --- signals ---

    def on_report(self, data: bytes) -> None:
        if data.startswith(self.model.battery_reply):
            self.heard = self.clock()
            if self.query is not None:
                self.finish_query(data)
            else:  # an answer to another program
                battery = self.model.battery(data)
                self.set_connected(battery is not None, battery, data, self.heard)
        elif data.startswith(self.model.mute_report) and len(data) > len(self.model.mute_report):
            self.on_press(data)
        else:
            self.host.log(T("другой сигнал", "other signal") + f" [{hex_bytes(data)}]")

    def on_press(self, data: bytes) -> None:
        now = self.clock()
        muted, *rest = data[len(self.model.mute_report):]
        press = Press(now, datetime.now(), hex_bytes(data), bool(muted))
        # 66 0A 00 00 came only from a headset that was being switched off: it says nothing about the microphone
        self.host.update(muted=bool(muted) if any(rest[:1]) else None)
        self.host.before_press()
        if self.host.passive:
            self.done(press, WATCHED)
            return
        self.probes += [Probe(now + offset, press, offset) for offset in PROBES_S]
        self.probes.sort(key=lambda probe: probe.due)

        outcome = self.media.pause_playing()
        if outcome.kind != player.NOTHING:  # something was playing, or the player did not answer
            if outcome.kind == player.PAUSED:
                self.pending = self.resumed = None  # a pause is more important than a delayed "continue"
            self.done(press, outcome.kind, outcome.apps, outcome.detail)
        elif not self.host.continue_on_press:
            self.done(press, SWITCHED_OFF)
        elif self.pending is not None:
            self.done(press, REPEATED)
        elif not self.connected:
            self.done(press, NOT_CONNECTED)
        elif self.connected_for() < STABLE_S:
            self.done(press, JUST_CONNECTED, after=self.connected_for())
        else:
            self.pending = press  # decided by the check at CONFIRM_AT_S

    def done(self, press: Press, result: str, apps: tuple[str, ...] = (), detail: str = "", after: float = 0.0) -> None:
        press.result, press.apps, press.detail, press.after = result, apps, detail, after
        self.host.press_done(press)
