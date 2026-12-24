import unittest
from enum import IntEnum

from mutepause import player
from mutepause.player import Player


class Status(IntEnum):
    STARTED, COMPLETED, CANCELED, ERROR = range(4)


class Playback(IntEnum):
    CLOSED, OPENED, CHANGING, STOPPED, PLAYING, PAUSED = range(6)


class Operation:
    """Like the real one: it can be waited for only once."""

    def __init__(self, result=None, status=Status.COMPLETED):
        self.result, self.status, self.waited = result, status, False

    def wait(self, timeout):
        assert timeout >= 0 and not self.waited
        self.waited = True
        return self.status

    def get_results(self):
        if self.status is Status.ERROR:
            raise OSError("refused by Windows")
        return self.result


class Session:
    def __init__(self, app, status, allows=True, answer=Status.COMPLETED, broken=False):
        self.source_app_user_model_id, self.playback_status = app, status
        self.allows, self.answer, self.broken, self.commands = allows, answer, broken, []

    def get_playback_info(self):
        if self.broken:
            raise OSError("the player is gone")
        return self

    def try_pause_async(self):
        self.commands.append("pause")
        return Operation(self.allows, self.answer)

    def try_play_async(self):
        self.commands.append("play")
        return Operation(self.allows, self.answer)


def media(*sessions, current=None, status=Status.COMPLETED):
    class Manager:
        @staticmethod
        def request_async():
            return Operation(Manager, status)

        @staticmethod
        def get_sessions():
            return list(sessions)

        @staticmethod
        def get_current_session():
            return current

    return lambda: (Manager, Playback, Status)


class Log(list):
    def error(self, text):
        self.append(text)


class Pause(unittest.TestCase):
    def pause(self, *sessions, dry_run=False, **options):
        self.log = Log()
        return Player(self.log, dry_run, media(*sessions, **options)).pause_playing()

    def test_everything_that_plays(self):
        a, b, c = Session("MSEdge", Playback.PLAYING), Session("Spotify.exe", Playback.PAUSED), Session("VLC", Playback.CHANGING)
        self.assertEqual(self.pause(a, b, c), player.Outcome(player.PAUSED, ("MSEdge", "VLC")))
        self.assertEqual((a.commands, b.commands, c.commands), (["pause"], [], ["pause"]))

    def test_nothing_plays(self):
        self.assertEqual(self.pause(), player.Outcome(player.NOTHING))
        self.assertEqual(self.pause(Session("MSEdge", Playback.PAUSED)), player.Outcome(player.NOTHING))

    def test_refused(self):
        self.assertEqual(self.pause(Session("MSEdge", Playback.PLAYING, allows=False)).kind, player.REFUSED_PAUSE)

    def test_one_hangs_the_other_is_paused(self):
        result = self.pause(Session("Bad", Playback.PLAYING, answer=Status.STARTED), Session("Good", Playback.PLAYING))
        self.assertEqual((result.kind, result.apps), (player.PAUSED, ("Good",)))
        self.assertIn("Bad", result.detail)

    def test_all_hang(self):
        self.assertEqual(self.pause(Session("Bad", Playback.PLAYING, answer=Status.STARTED)), player.Outcome(player.NO_ANSWER, ("Bad",)))
        self.assertEqual(self.pause(status=Status.STARTED), player.Outcome(player.NO_ANSWER))

    def test_a_broken_player_does_not_keep_the_others_playing(self):
        good = Session("Good", Playback.PLAYING)
        self.assertEqual(self.pause(Session("Gone", Playback.PLAYING, broken=True), good).apps, ("Good",))
        self.assertEqual(len(self.log), 1)

    def test_no_media_api(self):
        def broken():
            raise ImportError("no such API in this Windows")
        self.assertEqual(Player(Log(), api=broken).pause_playing().kind, player.ERROR)
        self.assertEqual(self.pause(status=Status.ERROR).kind, player.ERROR)

    def test_dry_run_sends_nothing(self):
        session = Session("MSEdge", Playback.PLAYING)
        self.assertEqual(self.pause(session, dry_run=True).kind, player.PAUSED)
        self.assertEqual(session.commands, [])


class Look(unittest.TestCase):
    def test_changes_nothing(self):
        a, b = Session("MSEdge", Playback.PLAYING), Session("Spotify.exe", Playback.PAUSED)
        self.assertEqual(Player(Log(), api=media(a, b)).look(), ["MSEdge PLAYING", "Spotify.exe PAUSED"])
        self.assertEqual(a.commands + b.commands, [])


class Resume(unittest.TestCase):
    def resume(self, session, dry_run=False):
        return Player(Log(), dry_run, media(current=session)).resume_current()

    def test_results(self):
        for session, kind, commands in (
            (Session("MSEdge", Playback.PAUSED), player.RESUMED, ["play"]),
            (Session("MSEdge", Playback.PAUSED, allows=False), player.REFUSED_PLAY, ["play"]),
            (Session("MSEdge", Playback.PLAYING), player.ALREADY, []),
            (Session("MSEdge", Playback.PAUSED, answer=Status.STARTED), player.NO_ANSWER, ["play"]),
        ):
            self.assertEqual(self.resume(session).kind, kind)
            self.assertEqual(session.commands, commands)
        self.assertEqual(self.resume(None).kind, player.NO_PLAYER)

    def test_dry_run_sends_nothing(self):
        session = Session("MSEdge", Playback.PAUSED)
        self.assertEqual(self.resume(session, dry_run=True).kind, player.RESUMED)
        self.assertEqual(session.commands, [])


if __name__ == "__main__":
    unittest.main()
