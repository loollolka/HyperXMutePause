"""HyperX Cloud III Wireless: кнопка мута микрофона работает как «пауза/продолжить» для плеера.

Каждое нажатие кнопки мута:
- если что-то играет, сразу ставит это на паузу;
- если ничего не играет, через CONFIRM_AT_S секунд продолжает текущий плеер, но только
  если наушники точно на связи: были на связи хотя бы STABLE_S секунд до нажатия
  и отвечают после него;
- страховка: если в течение ROLLBACK_S секунд после такого продолжения наушники
  пропали (значит, сигнал был от их выключения), пауза ставится обратно.

Зачем проверка: при выключении (в том числе автовыключении) и включении наушники
присылают такой же сигнал, как кнопка, и без проверки видео включалось само.
Связь проверяется запросом заряда 66 89: включённые наушники отвечают уровнем
заряда за несколько миллисекунд, выключенные или уснувшие не отвечают.

Работает с любым плеером, который Windows показывает в панели медиа
(YouTube и другие сайты в браузере, Spotify, Яндекс Музыка и т.д.).

Запуск без окна:  pythonw hyperx_mute_pause.py
Запуск с логом:   python  hyperx_mute_pause.py
"""
import asyncio
import logging
import logging.handlers
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# библиотеки лежат рядом со скриптом в lib\ (pip install --target lib -r requirements.txt)
sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))

import hid
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as SessionManager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
)

VID, PID = 0x03F0, 0x05B7  # HyperX Cloud III Wireless (USB-приёмник)
VENDOR_USAGE_PAGE = 0xFF13  # служебный канал HyperX
MUTE_REPORT = (0x66, 0x0A)  # 66 0A <1 = микрофон выключен, 0 = включён> ...
BATTERY_QUERY = [0x66, 0x89] + [0] * 60  # запрос заряда; 62 байта, как выходной отчёт приёмника
BATTERY_REPLY = (0x66, 0x89)  # ответ: 66 89 .. .. <заряд 1..100> ...

POLL_S = 2.0  # как часто спрашивать наушники, на связи ли они
REPLY_TIMEOUT_S = 0.25  # включённые наушники отвечают за 2-4 мс
STABLE_S = 6.0  # «продолжить» только если наушники на связи хотя бы столько до нажатия
CONFIRM_AT_S = 0.3  # и если они отвечают всё время до этой проверки после нажатия
ROLLBACK_S = 4.0  # если наушники пропали за столько после продолжения, ставим паузу обратно
# проверки связи после каждого сигнала: до CONFIRM_AT_S решают «продолжать ли»,
# после нужны для отката и для журнала
PROBES_S = (0.05, 0.15, CONFIRM_AT_S, 0.6, 1.0, 2.0, ROLLBACK_S)

# PLAYING: играет; CHANGING: переключается или грузится (например, следующее видео)
PAUSABLE = {PlaybackStatus.PLAYING, PlaybackStatus.CHANGING}
PLAYER_TIMEOUT_S = 5  # зависший плеер не должен блокировать кнопку

LOG_FILE = Path(__file__).with_suffix(".log")
handlers: list[logging.Handler] = [
    logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=1, encoding="utf-8")
]
if sys.stdout is not None:  # под pythonw консоли нет
    handlers.append(logging.StreamHandler(sys.stdout))
logging.basicConfig(level=logging.INFO, handlers=handlers,
                    format="%(asctime)s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
log = logging.getLogger()


def now() -> float:
    return time.monotonic()


def hex_bytes(data: list[int], n: int = 8) -> str:
    return " ".join(f"{b:02X}" for b in data[:n])


def battery_of(data: list[int] | None) -> int | None:
    """Заряд из ответа 66 89 или None, если наушники не на связи."""
    if data and len(data) >= 5 and tuple(data[:2]) == BATTERY_REPLY and 1 <= data[4] <= 100:
        return data[4]
    return None


# --- плеер -------------------------------------------------------------------

async def pause_playing() -> str | None:
    """Ставит на паузу всё, что играет. None, если ничего не играло."""
    manager = await SessionManager.request_async()
    paused = []
    for session in manager.get_sessions():
        if session.get_playback_info().playback_status in PAUSABLE:
            app = session.source_app_user_model_id
            ok = await session.try_pause_async()
            paused.append(app if ok else f"{app} (не дал поставить паузу)")
    return ("пауза в " + ", ".join(paused)) if paused else None


async def resume_current() -> tuple[bool, str]:
    """Продолжает текущий плеер из панели медиа. (продолжил ли, описание)"""
    manager = await SessionManager.request_async()
    session = manager.get_current_session()
    if session is None:
        return False, "плеер не найден"
    app = session.source_app_user_model_id
    status = session.get_playback_info().playback_status
    if status in PAUSABLE:
        return False, f"{app} уже играет"
    if await session.try_play_async():
        return True, f"продолжаю {app}"
    return False, f"{app} не дал продолжить ({getattr(status, 'name', status)})"


def run_player(coro):
    try:
        return True, asyncio.run(asyncio.wait_for(coro, PLAYER_TIMEOUT_S))
    except TimeoutError:
        return False, f"плеер не ответил за {PLAYER_TIMEOUT_S} с"
    except Exception as e:  # ошибка плеера не должна ронять скрипт
        log.exception("ошибка управления плеером")
        return False, f"ошибка управления плеером: {e!r}"


# --- наушники ----------------------------------------------------------------

@dataclass
class Press:
    t: float
    raw: str
    mic: str
    probes: list[tuple[float, bool]] = field(default_factory=list)  # (через сколько после сигнала, ответили ли)


class Headset:
    """Читает сигналы приёмника и следит, на связи ли наушники."""

    def __init__(self, dev) -> None:
        self.dev = dev
        self.connected: bool | None = None
        self.since = now()  # когда связь последний раз менялась
        self.next_poll = 0.0
        self.in_flight: float | None = None  # когда отправлен запрос без ответа
        self.in_flight_probe: tuple[Press, float] | None = None  # (нажатие, плановое смещение)
        self.probe_queue: list[tuple[float, Press, float]] = []  # (когда, нажатие, смещение)
        self.resume_pending: Press | None = None  # нажатие, которое ждёт проверки перед «продолжить»
        self.resumed: Press | None = None  # нажатие, по которому продолжили (для отката)

    # связь

    def set_connected(self, ok: bool, data: list[int] | None) -> None:
        if ok == self.connected:
            return
        self.connected, self.since = ok, now()
        if ok:
            log.info("наушники на связи (заряд %d%%, ответ [%s])", battery_of(data), hex_bytes(data))
            return
        log.info("наушники не отвечают (выключены или спят)%s",
                 f", ответ [{hex_bytes(data)}]" if data else "")
        # страховка: продолжили, а наушники сразу пропали, значит, сигнал был от их выключения
        press, self.resumed = self.resumed, None
        if press is not None and now() - press.t <= ROLLBACK_S:
            _, text = run_player(pause_playing())
            log.info("кнопка [%s] %s: ОТКАТ: через %.2f с после сигнала наушники пропали, похоже, "
                     "это было их выключение; %s", press.raw, press.mic, now() - press.t,
                     text or "уже ничего не играло")

    def stable_for(self) -> float:
        return now() - self.since if self.connected else 0.0

    def finish_query(self, data: list[int] | None) -> None:
        ok = battery_of(data) is not None
        sent_at = self.in_flight
        self.set_connected(ok, data)
        self.in_flight = None
        self.next_poll = now() + POLL_S
        if self.in_flight_probe is None:
            return
        press, offset = self.in_flight_probe
        self.in_flight_probe = None
        press.probes.append((sent_at - press.t, ok))
        if press is self.resume_pending:
            if not ok:
                self.resume_pending = None
                log.info("кнопка [%s] %s: НЕ продолжаю: через %.2f с после сигнала наушники не ответили, "
                         "похоже, это их выключение", press.raw, press.mic, sent_at - press.t)
            elif offset == CONFIRM_AT_S:
                self.resume_pending = None
                ok_player, result = run_player(resume_current())
                resumed, text = result if ok_player else (False, result)
                if resumed:
                    self.resumed = press
                log.info("кнопка [%s] %s: %s", press.raw, press.mic, text)
        if offset == PROBES_S[-1]:
            log.info("связь после сигнала [%s]: %s", press.raw,
                     ", ".join(f"+{o:.2f} с {'да' if k else 'нет'}" for o, k in press.probes))

    # сигналы

    def on_press(self, data: list[int]) -> None:
        t = now()
        press = Press(t, hex_bytes(data), "микрофон выкл" if data[2] else "микрофон вкл")
        self.probe_queue += [(t + off, press, off) for off in PROBES_S]
        self.probe_queue.sort(key=lambda p: p[0])

        ok, text = run_player(pause_playing())
        if not ok or text:  # что-то играло и встало на паузу, или плеер не ответил
            if ok:
                self.resume_pending = None  # пауза важнее отложенного «продолжить»
            log.info("кнопка [%s] %s: %s", press.raw, press.mic, text)
            return
        # ничего не играло: это «продолжить», но только если наушники точно на связи
        if self.resume_pending is not None:
            log.info("кнопка [%s] %s: повторное нажатие во время проверки, пропускаю", press.raw, press.mic)
            return
        stable = self.stable_for()
        if stable < STABLE_S:
            state = "не на связи" if not self.connected else f"на связи только {stable:.1f} с"
            log.info("кнопка [%s] %s: ничего не играет; НЕ продолжаю: наушники %s "
                     "(похоже на их включение или выключение)", press.raw, press.mic, state)
            return
        self.resume_pending = press  # решение примем после проверки через CONFIRM_AT_S

    def on_report(self, data: list[int]) -> None:
        if tuple(data[:2]) == BATTERY_REPLY:
            if self.in_flight is not None:
                self.finish_query(data)
            else:  # наушники прислали заряд сами
                self.set_connected(battery_of(data) is not None, data)
        elif len(data) >= 3 and tuple(data[:2]) == MUTE_REPORT:
            self.on_press(data)
        else:
            log.info("другой сигнал [%s]", hex_bytes(data))

    def tick(self) -> None:
        t = now()
        if self.in_flight is None:
            probe = self.probe_queue.pop(0) if self.probe_queue and self.probe_queue[0][0] <= t else None
            if probe or t >= self.next_poll:
                self.dev.write(BATTERY_QUERY)
                self.in_flight = t
                self.in_flight_probe = (probe[1], probe[2]) if probe else None
        data = self.dev.read(64, timeout_ms=20)
        if data:
            self.on_report(data)
        if self.in_flight is not None and now() - self.in_flight > REPLY_TIMEOUT_S:
            self.finish_query(None)


def open_headset():
    for info in hid.enumerate(VID, PID):
        if info["usage_page"] == VENDOR_USAGE_PAGE:
            d = hid.device()
            d.open_path(info["path"])
            return d
    return None


def main() -> None:
    log.info("запущен: кнопка мута = пауза/продолжить, с проверкой связи с наушниками")
    while True:
        dev = None
        try:
            dev = open_headset()
            if dev is None:
                time.sleep(5)  # приёмник не вставлен, ждём
                continue
            log.info("приёмник наушников найден")
            headset = Headset(dev)
            while True:
                headset.tick()
        except KeyboardInterrupt:
            raise
        except OSError as e:
            log.info("связь с приёмником потеряна (%s), переподключаюсь", e)
            time.sleep(2)
        except Exception:
            # любая другая ошибка не должна останавливать скрипт: пишем её в журнал и переподключаемся
            log.exception("неожиданная ошибка, переподключаюсь")
            time.sleep(2)
        finally:
            if dev is not None:
                try:
                    dev.close()
                except Exception:
                    pass


def log_fatal(exc_type, exc, tb) -> None:
    """Под pythonw консоли нет: без этого текст падения теряется."""
    log.critical("скрипт упал", exc_info=(exc_type, exc, tb))


if __name__ == "__main__":
    sys.excepthook = log_fatal
    try:
        main()
    except KeyboardInterrupt:
        pass
