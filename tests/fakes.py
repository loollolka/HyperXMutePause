"""A headset, a player and a clock that exist only in memory: the tests touch no device and no media."""
import heapq
from dataclasses import replace

from mutepause import headset, player
from mutepause.headset import MODELS, Headset
from mutepause.worker import State

MODEL = MODELS[0]
MUTED = bytes.fromhex("660A0101") + bytes(58)
UNMUTED = bytes.fromhex("660A0001") + bytes(58)
GOODBYE = bytes.fromhex("660A0000") + bytes(58)  # a headset that is being switched off
ZEROS = bytes.fromhex("6689") + bytes(60)  # the answer of the receiver while the headset is off


def charge(percent: int) -> bytes:
    return bytes([0x66, 0x89, 0x0E, 0xD0, percent]) + bytes(57)


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


class Device:
    """The receiver. Things happen at planned times while the program waits in read()."""

    def __init__(self, clock: Clock, on: bool = True, zeros: bool = True) -> None:
        self.clock, self.on, self.zeros = clock, on, zeros
        self.lose = 0  # how many of the next answers get lost
        self.questions: list[float] = []
        self.events: list = []
        self.count = 0

    def plan(self, after: float, what) -> None:
        self.count += 1
        heapq.heappush(self.events, (self.clock.now + after, self.count, what))

    def turn(self, on: bool) -> None:
        self.on = on

    def write(self, data) -> int:
        assert bytes(data) == MODEL.battery_query and len(data) == 62
        self.questions.append(self.clock.now)
        if self.lose:
            self.lose -= 1
        elif self.on:
            self.plan(0.003, charge(64))
        elif self.zeros:
            self.plan(0.003, ZEROS)
        return len(data)

    def read(self, size: int, timeout_ms: int) -> list[int]:
        assert timeout_ms >= 1  # 0 would wait forever
        end = self.clock.now + timeout_ms / 1000
        while self.events and self.events[0][0] <= end:
            at, _, what = heapq.heappop(self.events)
            self.clock.now = max(self.clock.now, at)
            if isinstance(what, bytes):
                return list(what[:size])
            what()
        self.clock.now = end
        return []


class Media:
    """One player."""

    def __init__(self, clock: Clock, playing: bool = False) -> None:
        self.clock, self.playing = clock, playing
        self.problem: str | None = None
        self.commands: list[tuple[str, float]] = []

    def pause_playing(self) -> player.Outcome:
        if self.problem:
            return player.Outcome(self.problem, ("Spotify.exe",))
        if not self.playing:
            return player.Outcome(player.NOTHING)
        self.playing = False
        self.commands.append(("pause", self.clock.now))
        return player.Outcome(player.PAUSED, ("Spotify.exe",))

    def resume_current(self) -> player.Outcome:
        self.playing = True
        self.commands.append(("play", self.clock.now))
        return player.Outcome(player.RESUMED, ("Spotify.exe",))


class Host:
    """What worker.Worker is for Headset."""

    def __init__(self) -> None:
        self.passive = False
        self.continue_on_press = True
        self.state = State(receiver=True)
        self.lines: list[str] = []
        self.results: list[str] = []

    def update(self, **changes) -> None:
        self.state = replace(self.state, **changes)

    def log(self, text: str) -> None:
        self.lines.append(text)

    def before_press(self) -> None:
        pass

    def press_done(self, press: headset.Press) -> None:
        self.results.append(press.result)
        self.update(press=replace(press))


class Bench:
    """Everything together."""

    def __init__(self, on: bool = True, playing: bool = False, zeros: bool = True) -> None:
        self.clock = Clock()
        self.device = Device(self.clock, on, zeros)
        self.media = Media(self.clock, playing)
        self.host = Host()
        self.headset = Headset(self.device, MODEL, self.media, self.host, self.clock)

    def run(self, seconds: float) -> None:
        end = self.clock.now + seconds
        while self.clock.now < end:
            self.headset.tick()

    def press(self, report: bytes = MUTED, after: float = 0.001) -> float:
        """Plans a press and returns the time of it."""
        self.device.plan(after, report)
        return self.clock.now + after

    def commands(self) -> list[str]:
        return [name for name, _ in self.media.commands]
