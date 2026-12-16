"""HyperX Cloud III Wireless: кнопка мута микрофона ставит плеер на паузу.

Каждое нажатие кнопки мута (и когда микрофон выключается, и когда включается)
ставит на паузу всё, что сейчас играет. Сам скрипт никогда ничего не запускает:
продолжить воспроизведение можно только в самом плеере.

Почему нет автопродолжения: при автовыключении наушники присылают тот же сигнал,
что и кнопка («микрофон включён»), и автопродолжение включало видео само.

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
from pathlib import Path

# библиотеки лежат рядом со скриптом в lib\ (pip install --target lib -r requirements.txt)
sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))

import hid
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as SessionManager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
)

VID, PID = 0x03F0, 0x05B7  # HyperX Cloud III Wireless (USB-приёмник)
VENDOR_USAGE_PAGE = 0xFF13  # служебный канал HyperX, по нему приходит мут
MUTE_REPORT = (0x66, 0x0A)  # 66 0A <1 = микрофон выключен, 0 = включён> ...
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


def hex_bytes(data: list[int], n: int = 8) -> str:
    return " ".join(f"{b:02X}" for b in data[:n])


async def pause_everything() -> str:
    """Ставит на паузу все плееры, которые сейчас играют. Ничего не запускает."""
    manager = await SessionManager.request_async()
    paused, idle = [], []
    for session in manager.get_sessions():
        app = session.source_app_user_model_id
        status = session.get_playback_info().playback_status
        if status in PAUSABLE:
            ok = await session.try_pause_async()
            paused.append(app if ok else f"{app} (не дал поставить паузу)")
        else:
            idle.append(f"{app}: {getattr(status, 'name', status)}")
    if paused:
        return "пауза в " + ", ".join(paused)
    return "ничего не играет" + (f" ({', '.join(idle)})" if idle else "")


def open_headset() -> hid.device | None:
    for info in hid.enumerate(VID, PID):
        if info["usage_page"] == VENDOR_USAGE_PAGE:
            d = hid.device()
            d.open_path(info["path"])
            return d
    return None


def handle_report(data: list[int]) -> None:
    raw = hex_bytes(data)
    if len(data) < 3 or tuple(data[:2]) != MUTE_REPORT:
        # всё остальное только записываем: так видно, что присылают наушники
        # при включении, выключении и т.п.
        log.info("другой сигнал [%s]", raw)
        return
    mic = "микрофон выкл" if data[2] else "микрофон вкл"
    try:
        result = asyncio.run(asyncio.wait_for(pause_everything(), PLAYER_TIMEOUT_S))
    except TimeoutError:
        result = f"плеер не ответил за {PLAYER_TIMEOUT_S} с"
    except Exception:  # ошибка плеера не должна ронять скрипт
        log.exception("кнопка [%s] %s: ошибка управления плеером", raw, mic)
        return
    log.info("кнопка [%s] %s: %s", raw, mic, result)


def main() -> None:
    log.info("запущен, жду кнопку мута HyperX Cloud III Wireless (режим: только пауза)")
    while True:
        dev = None
        try:
            dev = open_headset()
            if dev is None:
                time.sleep(5)  # приёмник не вставлен, ждём
                continue
            log.info("приёмник наушников найден")
            while True:
                data = dev.read(64, timeout_ms=1000)
                if data:
                    handle_report(data)
        except KeyboardInterrupt:
            raise
        except OSError as e:
            log.info("связь с приёмником потеряна (%s), переподключаюсь", e)
            time.sleep(2)
        except Exception:
            # любая другая ошибка (например, приёмник вынули посреди чтения) не должна
            # останавливать скрипт: пишем её в журнал и переподключаемся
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
