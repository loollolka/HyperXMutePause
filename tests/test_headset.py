import unittest

from mutepause import headset, player
from tests.fakes import GOODBYE, MUTED, UNMUTED, Bench


class Presses(unittest.TestCase):
    def test_playing_is_paused_at_once(self):
        for report in (MUTED, UNMUTED):
            bench = Bench(playing=True)
            bench.run(10)
            pressed = bench.press(report)
            bench.run(1)
            self.assertEqual(bench.commands(), ["pause"])
            self.assertAlmostEqual(bench.media.commands[0][1], pressed, delta=0.01)
            self.assertEqual(bench.host.state.press.result, player.PAUSED)

    def test_nothing_playing_continues_after_the_check(self):
        for report in (MUTED, UNMUTED):
            bench = Bench()
            bench.run(10)
            pressed = bench.press(report)
            bench.run(1)
            self.assertEqual(bench.commands(), ["play"])
            self.assertAlmostEqual(bench.media.commands[0][1] - pressed, headset.CONFIRM_AT_S, delta=0.03)

    def test_every_press_switches(self):
        bench = Bench(playing=True)
        bench.run(10)
        for report in (MUTED, UNMUTED, MUTED, UNMUTED):
            bench.press(report)
            bench.run(3)
        self.assertEqual(bench.commands(), ["pause", "play", "pause", "play"])

    def test_two_quick_presses_continue_once(self):
        bench = Bench()
        bench.run(10)
        bench.press(MUTED)
        bench.press(UNMUTED, after=0.1)
        bench.run(1)
        self.assertEqual(bench.commands(), ["play"])
        self.assertIn(headset.REPEATED, bench.host.results)

    def test_continue_can_be_switched_off(self):
        bench = Bench(playing=True)
        bench.host.continue_on_press = False
        bench.run(10)
        bench.press(MUTED)
        bench.run(3)
        bench.press(UNMUTED)
        bench.run(3)
        self.assertEqual(bench.commands(), ["pause"])
        self.assertEqual(bench.host.state.press.result, headset.SWITCHED_OFF)

    def test_a_player_that_hangs_is_not_continued(self):
        for problem in (player.NO_ANSWER, player.ERROR, player.REFUSED_PAUSE):
            bench = Bench()
            bench.media.problem = problem
            bench.run(10)
            bench.press()
            bench.run(1)
            self.assertEqual(bench.commands(), [])
            self.assertEqual(bench.host.state.press.result, problem)


class SwitchingOnAndOff(unittest.TestCase):
    """The headset sends the signal of the button also when it is switched on or off."""

    def test_signal_of_switching_on(self):
        bench = Bench(on=False)
        bench.run(10)
        bench.device.plan(0, lambda: bench.device.turn(True))
        bench.press(MUTED, after=0.01)
        bench.run(3)
        bench.press(UNMUTED)
        bench.run(2)
        self.assertEqual(bench.commands(), [])
        self.assertEqual(bench.host.results, [headset.NOT_CONNECTED, headset.JUST_CONNECTED])

    def test_signal_of_switching_off(self):
        for zeros in (True, False):  # the receiver answers with zeros or not at all
            bench = Bench(zeros=zeros)
            bench.run(10)
            bench.device.plan(0, lambda: bench.device.turn(False))
            bench.press(GOODBYE)
            bench.run(6)
            self.assertEqual(bench.commands(), [])
            self.assertIs(bench.host.state.connected, False)
            self.assertIn(bench.host.results[0], (headset.GOING_OFF, headset.NOT_CONNECTED))

    def test_continue_is_taken_back_if_the_headset_goes_away(self):
        for zeros in (True, False):
            for after in (0.5, 1.5, 2.1, 3.9):
                bench = Bench(zeros=zeros)
                bench.run(10)
                bench.press()
                bench.device.plan(after, lambda: bench.device.turn(False))
                bench.run(8)
                self.assertEqual(bench.commands(), ["play", "pause"], (zeros, after))
                self.assertEqual(bench.host.state.press.result, headset.ROLLED_BACK)

    def test_later_the_headset_may_go_away(self):
        bench = Bench()
        bench.run(10)
        bench.press()
        bench.device.plan(5, lambda: bench.device.turn(False))
        bench.run(12)
        self.assertEqual(bench.commands(), ["play"])

    def test_pause_by_hand_cancels_taking_back(self):
        bench = Bench()
        bench.run(10)
        bench.press(MUTED)
        bench.press(UNMUTED, after=1)
        bench.device.plan(1.5, lambda: setattr(bench.media, "playing", True))  # started again by hand
        bench.device.plan(2, lambda: bench.device.turn(False))
        bench.run(8)
        self.assertEqual(bench.commands(), ["play", "pause"])


class Connection(unittest.TestCase):
    def test_state(self):
        bench = Bench()
        bench.run(1)
        self.assertEqual((bench.host.state.connected, bench.host.state.battery), (True, 64))
        bench.device.turn(False)
        bench.run(3)
        self.assertEqual((bench.host.state.connected, bench.host.state.battery), (False, None))

    def test_one_lost_answer_is_not_the_end(self):
        bench = Bench()
        bench.run(10)
        bench.press()
        bench.run(1)
        bench.device.lose = 1
        bench.run(5)
        self.assertEqual(bench.commands(), ["play"])
        self.assertIs(bench.host.state.connected, True)
        self.assertGreater(bench.headset.connected_for(), 15)

    def test_a_lost_answer_during_the_check_prevents_continue(self):
        bench = Bench()
        bench.run(10)
        bench.press()
        bench.device.plan(0.1, lambda: setattr(bench.device, "lose", 1))
        bench.run(3)
        self.assertEqual(bench.commands(), [])
        self.assertEqual(bench.host.results, [headset.GOING_OFF])

    def test_microphone(self):
        bench = Bench()
        bench.run(10)
        self.assertIsNone(bench.host.state.muted)
        for report, muted in ((MUTED, True), (UNMUTED, False), (GOODBYE, None)):
            bench.press(report)
            bench.run(1)
            self.assertIs(bench.host.state.muted, muted)

    def test_questions_are_rare(self):
        bench = Bench()
        bench.run(60)
        self.assertLessEqual(len(bench.device.questions), 31)

    def test_after_sleep_the_connection_must_settle_again(self):
        bench = Bench()
        bench.run(10)
        bench.clock.now += 3600
        bench.press()
        bench.run(2)
        self.assertEqual(bench.commands(), [])
        bench.run(6)
        bench.press()
        bench.run(1)
        self.assertEqual(bench.commands(), ["play"])

    def test_other_signals_are_only_logged(self):
        bench = Bench(playing=True)
        for report in ("660D0ED030", "660B01", "66", "0A01", "660A"):
            bench.device.plan(1, bytes.fromhex(report))
        bench.run(3)
        self.assertEqual(bench.commands(), [])
        self.assertEqual(sum("other signal" in line for line in bench.host.lines), 5)


class NextToTheOldVersion(unittest.TestCase):
    def test_sends_nothing_and_touches_no_player(self):
        bench = Bench(playing=True)
        bench.host.passive = True
        for second in range(0, 20, 2):  # the old version asks, both programs hear the answer
            bench.device.plan(second, bytes([0x66, 0x89, 0, 0, 50]))
        bench.press(MUTED, after=5)
        bench.press(UNMUTED, after=8)
        bench.run(12)
        self.assertEqual((bench.device.questions, bench.commands()), ([], []))
        self.assertEqual((bench.host.state.connected, bench.host.state.battery, bench.host.state.muted), (True, 50, False))
        self.assertEqual(bench.host.results, [headset.WATCHED] * 2)
        bench.run(20)  # no more answers
        self.assertIs(bench.host.state.connected, False)

    def test_takes_over_when_the_old_version_is_closed(self):
        bench = Bench()
        bench.host.passive = True
        for second in range(0, 12, 2):
            bench.device.plan(second, bytes([0x66, 0x89, 0, 0, 50]))
        bench.run(11)
        bench.host.passive = False
        bench.press()
        bench.run(1)
        self.assertEqual(bench.commands(), ["play"])

    def test_steps_back_during_a_check(self):
        bench = Bench()
        bench.run(10)
        bench.press()
        bench.device.plan(0.1, lambda: setattr(bench.host, "passive", True))
        bench.run(3)
        self.assertEqual(bench.commands(), [])


if __name__ == "__main__":
    unittest.main()
