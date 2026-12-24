"""Players: everything that Windows shows in its media panel (browsers, Spotify and so on)."""
import time
from dataclasses import dataclass

TIMEOUT_S = 5.0  # a player that hangs must not block the button

PAUSED = "paused"
NOTHING = "nothing plays"
RESUMED = "resumed"
NO_PLAYER = "no player"
ALREADY = "already plays"
REFUSED_PAUSE = "refused to pause"
REFUSED_PLAY = "refused to play"
NO_ANSWER = "no answer"
ERROR = "error"


@dataclass(frozen=True)
class Outcome:
    kind: str
    apps: tuple[str, ...] = ()  # app ids as Windows gives them, for example MSEdge
    detail: str = ""


def windows_media():
    """The Windows media API. Loaded late: tests and pictures work without it."""
    from winrt.windows.foundation import AsyncStatus
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Playback,
    )
    return Manager, Playback, AsyncStatus


class Player:
    def __init__(self, log, dry_run: bool = False, api=windows_media) -> None:
        self.log = log
        self.dry_run = dry_run  # look at the players, but send them nothing
        self.api = api

    def look(self) -> list[str]:
        """The players that Windows shows now, for the log. Changes nothing. Also loads the media library
        ahead of time, so that the first press does not have to wait for it."""
        Manager, _, _ = self.api()
        found = []
        for session in self._wait(Manager.request_async(), time.monotonic() + TIMEOUT_S).get_sessions():
            status = session.get_playback_info().playback_status
            found.append(f"{session.source_app_user_model_id} {getattr(status, 'name', status)}")
        return found

    def pause_playing(self) -> Outcome:
        """Pauses everything that is playing."""
        return self._guard(self._pause)

    def resume_current(self) -> Outcome:
        """Continues the player that Windows calls the current one."""
        return self._guard(self._resume)

    def _guard(self, action) -> Outcome:
        try:
            return action(time.monotonic() + TIMEOUT_S)
        except TimeoutError:
            return Outcome(NO_ANSWER)
        except Exception as error:  # a problem with a player must not stop the program
            self.log.error("media error")
            return Outcome(ERROR, detail=repr(error))

    def _wait(self, operation, deadline: float):
        """The result of a Windows operation. One operation can be waited for only once."""
        status = operation.wait(max(0.0, deadline - time.monotonic()))
        if status == self.api()[2].STARTED:
            raise TimeoutError
        return operation.get_results()  # raises the error of a failed operation

    def _pause(self, deadline: float) -> Outcome:
        Manager, Playback, _ = self.api()
        # CHANGING: loading or switching, for example to the next video
        pausable = (Playback.PLAYING, Playback.CHANGING)
        asked, paused, refused, silent = [], [], [], []
        for session in self._wait(Manager.request_async(), deadline).get_sessions():
            app = ""
            try:
                app = session.source_app_user_model_id
                if session.get_playback_info().playback_status in pausable:
                    asked.append((app, None if self.dry_run else session.try_pause_async()))
            except Exception:  # one broken player must not keep the others playing
                self.log.error(f"media error in {app or 'a player'}")
        for app, operation in asked:
            try:
                (paused if operation is None or self._wait(operation, deadline) else refused).append(app)
            except TimeoutError:
                silent.append(app)
            except Exception:
                self.log.error(f"media error in {app}")
                refused.append(app)
        if paused:
            return Outcome(PAUSED, tuple(paused), ", ".join(f"{app}: not paused" for app in refused + silent))
        if refused:
            return Outcome(REFUSED_PAUSE, tuple(refused + silent))
        return Outcome(NO_ANSWER, tuple(silent)) if silent else Outcome(NOTHING)

    def _resume(self, deadline: float) -> Outcome:
        Manager, Playback, _ = self.api()
        session = self._wait(Manager.request_async(), deadline).get_current_session()
        if session is None:
            return Outcome(NO_PLAYER)
        app = session.source_app_user_model_id
        status = session.get_playback_info().playback_status
        if status in (Playback.PLAYING, Playback.CHANGING):
            return Outcome(ALREADY, (app,))
        if self.dry_run or self._wait(session.try_play_async(), deadline):
            return Outcome(RESUMED, (app,))
        return Outcome(REFUSED_PLAY, (app,), getattr(status, "name", str(status)))
