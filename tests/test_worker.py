import threading
import time
import unittest
import unittest.mock

from mutepause import headset, player, view, worker
from mutepause.lang import set_language
from mutepause.settings import Settings
from mutepause.worker import State, Worker
from tests.fakes import MODEL, MUTED, charge


class Device:
    """A receiver in real time."""

    def __init__(self):
        self.reports, self.ready, self.closed, self.questions = [], threading.Condition(), False, 0

    def send(self, report):
        with self.ready:
            self.reports.append(report)
            self.ready.notify()

    def write(self, data):
        self.questions += 1
        self.send(charge(64))
        return len(data)

    def read(self, size, timeout_ms):
        with self.ready:
            self.ready.wait_for(lambda: self.reports, timeout_ms / 1000)
            report = self.reports.pop(0) if self.reports else b""
        if report == "unplugged":
            raise OSError("read error")
        return list(report)

    def close(self):
        self.closed = True


class Devices:
    def __init__(self, device=None, other="", blocked=False):
        self.device, self.other, self.blocked = device, other, blocked

    def find(self):
        return (MODEL, b"path") if self.device else None

    def open_device(self, path):
        if self.blocked:
            raise OSError("open failed")
        return self.device

    def other_headset(self):
        return self.other


class Old:
    def __init__(self, running=(), task=False):
        self.pids, self.task = list(running), task

    def running(self):
        return self.pids

    def has_task(self):
        return self.task


class Media:
    commands = 0
    broken = False

    def look(self):
        if self.broken:
            raise OSError("class not registered")
        return ["MSEdge PAUSED"]

    def pause_playing(self):
        self.commands += 1
        return player.Outcome(player.PAUSED, ("no-such-player.exe",))


class Log(list):
    def __call__(self, text):
        self.append(text)

    error = __call__


class TheThread(unittest.TestCase):
    def start(self, devices, old=None, **options):
        self.log, self.media, self.changed = Log(), Media(), threading.Event()
        thread = Worker(Settings(), self.log, self.media, old or Old(), self.changed.set, devices=devices, **options)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(thread.stop)
        return thread

    def until(self, condition, seconds=3.0):
        end = time.monotonic() + seconds
        while not condition():
            self.assertLess(time.monotonic(), end, self.log)
            time.sleep(0.005)

    def test_a_press(self):
        device = Device()
        thread = self.start(Devices(device))
        self.until(lambda: thread.state.connected)
        device.send(MUTED)
        self.until(lambda: thread.state.press)
        self.assertEqual((thread.state.press.result, thread.state.press.names, thread.state.muted),
                         (player.PAUSED, ("no-such-player",), True))
        self.assertTrue(any("Paused no-such-player (no-such-player.exe)" in line for line in self.log), self.log)

    def test_receiver_is_plugged_in_later_and_pulled_out(self):
        devices = Devices(other="HyperX Cloud II Wireless (0951:1718)")
        thread = self.start(devices)
        self.until(lambda: thread.state.receiver is False)
        self.assertIn("Cloud II", thread.state.other)
        devices.device = device = Device()
        thread.devices_changed()
        self.until(lambda: thread.state.connected)
        self.assertEqual(thread.state.other, "")
        devices.device = None
        device.send("unplugged")
        self.until(lambda: device.closed and thread.state.connected is None)
        thread.devices_changed()
        self.until(lambda: thread.state.receiver is False)

    def test_receiver_that_does_not_open(self):
        thread = self.start(Devices(Device(), blocked=True))
        self.until(lambda: thread.state.blocked)
        self.assertEqual(view.describe(thread.state).dot, "bad")

    def test_old_version(self):
        device, old = Device(), Old(running=[1234], task=True)
        thread = self.start(Devices(device), old)
        self.until(lambda: thread.state.receiver)
        self.assertTrue(thread.passive and thread.state.old_task)
        device.send(MUTED)
        self.until(lambda: thread.state.press)
        self.assertEqual((thread.state.press.result, self.media.commands, device.questions), (headset.WATCHED, 0, 0))
        old.pids, old.task = [], False
        thread.look_again()
        self.until(lambda: not thread.passive)
        self.assertFalse(thread.state.old_task)
        self.until(lambda: device.questions)

    def test_only_the_task_is_left_and_then_removed(self):
        old = Old(task=True)
        thread = self.start(Devices(), old)
        self.until(lambda: thread.state.old_task)
        self.assertFalse(thread.passive)
        old.task = False
        thread.look_again()
        self.until(lambda: not thread.state.old_task)

    def test_dry_run(self):
        device = Device()
        thread = self.start(Devices(device), dry_run=True)
        self.until(lambda: thread.state.receiver)
        device.send(MUTED)
        self.until(lambda: thread.state.press)
        self.assertEqual((self.media.commands, device.questions), (0, 0))

    def test_players_are_listed_at_the_start(self):
        thread = self.start(Devices(Device()))
        self.until(lambda: thread.state.receiver)
        self.assertIn("players now: MSEdge PAUSED", self.log)

    def test_works_on_without_the_media_api(self):
        with unittest.mock.patch.object(Media, "broken", True):
            thread = self.start(Devices(Device()))
            self.until(lambda: thread.state.connected)
        self.assertTrue(any("does not let programs" in line for line in self.log), self.log)

    def test_stops_quickly(self):
        for devices in (Devices(), Devices(Device())):
            thread = self.start(devices)
            self.until(lambda: thread.state.receiver is not None)
            thread.stop()
            thread.join(1.5)
            self.assertFalse(thread.is_alive())


class Words(unittest.TestCase):
    def tearDown(self):
        set_language("en")

    def results(self):
        names = [getattr(headset, name) for name in ("CHECKING SWITCHED_OFF REPEATED NOT_CONNECTED JUST_CONNECTED "
                                                     "GOING_OFF ROLLED_BACK WATCHED").split()]
        return names + [getattr(player, name) for name in ("PAUSED RESUMED NO_PLAYER ALREADY REFUSED_PAUSE "
                                                           "REFUSED_PLAY NO_ANSWER ERROR").split()]

    def test_every_result_has_its_own_words(self):
        for language in ("en", "ru"):
            set_language(language)
            checking = None
            for result in self.results():
                press = headset.Press(0, None, "66 0A", True, result, ("MSEdge",), ("Microsoft Edge",))
                text = view.press_text(press)
                checking = checking or text
                self.assertTrue(text and (result == headset.CHECKING or text != checking), result)
                self.assertLess(len(text), 47, text)  # one line of the window
                self.assertIn(text, view.press_for_log(press))

    def test_states(self):
        for language in ("en", "ru"):
            set_language(language)
            for state, dot, words in (
                (State(), "off", ""),
                (State(receiver=False), "bad", "HyperX Cloud III Wireless"),
                (State(receiver=False, other="HyperX Cloud Alpha (0951:1743)"), "bad", "HyperX Cloud Alpha"),
                (State(receiver=True, connected=False), "off", ""),
                (State(receiver=True, connected=True, battery=64, muted=True), "ok", "64%"),
            ):
                page = view.describe(state)
                self.assertEqual(page.dot, dot)
                self.assertIn(words, page.status)
                self.assertLess(len(page.tip), 128)  # the limit of Windows
                self.assertFalse(page.note)
            self.assertTrue(view.describe(State(old_task=True)).note_button)

    def test_microphone_is_unknown_without_the_headset(self):
        self.assertIn("Unknown", view.describe(State(receiver=True, connected=False, muted=True)).microphone)
        self.assertEqual(view.describe(State(receiver=True, connected=True, muted=True)).microphone, "Muted")
        self.assertEqual(view.describe(State(receiver=True, connected=True, muted=False)).microphone, "On")


if __name__ == "__main__":
    unittest.main()
