"""HyperX Cloud III Wireless: кнопка мута микрофона ставит плеер на паузу.

Микрофон выключили  -> если что-то играет, ставим на паузу.
Микрофон включили   -> если паузу поставили мы, продолжаем воспроизведение.

Работает с любым плеером, который Windows показывает во всплывающей панели
медиа (Spotify, YouTube в браузере, Яндекс Музыка, VLC и т.д.).

Запуск без окна:  pythonw hyperx_mute_pause.py
Запуск с логом:   python  hyperx_mute_pause.py
"""
import asyncio
import logging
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

# --- настройки ---------------------------------------------------------------
RESUME_ON_UNMUTE = True  # False: включение микрофона ничего не делает
# -----------------------------------------------------------------------------

VID, PID = 0x03F0, 0x05B7  # HyperX Cloud III Wireless (USB-приёмник)
VENDOR_USAGE_PAGE = 0xFF13  # служебный канал HyperX, по нему приходит мут
MUTE_REPORT = (0x66, 0x0A)  # 66 0A <1 = мут, 0 = микрофон включён> ...

LOG_FILE = Path(__file__).with_suffix(".log")
handlers = [logging.FileHandler(LOG_FILE, encoding="utf-8")]
if sys.stdout is not None:  # под pythonw консоли нет
    handlers.append(logging.StreamHandler(sys.stdout))
logging.basicConfig(level=logging.INFO, handlers=handlers,
                    format="%(asctime)s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
log = logging.getLogger()

paused_app_id: str | None = None  # какой плеер поставили на паузу мы


async def on_mute() -> None:
    global paused_app_id
    manager = await SessionManager.request_async()
    session = manager.get_current_session()
    if session is None:
        log.info("мут: плеер не найден")
        return
    app = session.source_app_user_model_id
    if session.get_playback_info().playback_status != PlaybackStatus.PLAYING:
        log.info("мут: %s и так не играет", app)
        return
    if await session.try_pause_async():
        paused_app_id = app
        log.info("мут: пауза в %s", app)
    else:
        log.info("мут: %s не дал поставить паузу", app)


async def on_unmute() -> None:
    global paused_app_id
    app, paused_app_id = paused_app_id, None
    if not RESUME_ON_UNMUTE or app is None:
        log.info("микрофон включён")
        return
    manager = await SessionManager.request_async()
    for session in manager.get_sessions():
        if session.source_app_user_model_id == app:
            ok = await session.try_play_async()
            log.info("микрофон включён: %s %s", "продолжаю" if ok else "не смог продолжить", app)
            return
    log.info("микрофон включён: %s уже закрыт", app)


def open_headset() -> hid.device | None:
    for info in hid.enumerate(VID, PID):
        if info["usage_page"] == VENDOR_USAGE_PAGE:
            d = hid.device()
            d.open_path(info["path"])
            return d
    return None


def main() -> None:
    log.info("запущен, жду кнопку мута HyperX Cloud III Wireless")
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
                if len(data) >= 3 and tuple(data[:2]) == MUTE_REPORT:
                    try:
                        asyncio.run(on_mute() if data[2] else on_unmute())
                    except Exception:  # ошибка плеера не должна ронять скрипт
                        log.exception("ошибка управления плеером")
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
