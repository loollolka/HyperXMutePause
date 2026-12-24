"""From the state of the program to words: the texts of the window, of the tray icon and of the log."""
from dataclasses import dataclass

from . import NAME, headset, player
from .headset import MODELS, Press
from .lang import T, seconds

MODEL = MODELS[0].name


@dataclass(frozen=True)
class Page:
    """The changing part of the window."""
    title: str
    dot: str  # "ok", "off" or "bad"
    status: str
    microphone: str
    press_time: str
    press: str
    note_title: str  # empty: there is no note
    note: str
    note_button: str
    tip: str  # for the tray icon


def describe(state) -> Page:
    title, dot, status = _headset(state)
    microphone = {True: T("Выключен", "Muted"), False: T("Включён", "On")}.get(
        state.muted if state.connected else None, T("Неизвестно до первого нажатия", "Unknown until the first press"))
    note_title, note, note_button = _old_version(state)
    tip = [title]
    if state.connected:
        tip[0] += T(f", заряд {state.battery}%", f", battery {state.battery}%") if state.battery else ""
        if state.muted is not None:
            tip.append(T("Микрофон выключен", "Microphone muted") if state.muted else T("Микрофон включён", "Microphone on"))
    if state.old_running:
        tip = [note_title]
    return Page(title, dot, status, microphone,
                f"{state.press.at:%H:%M:%S}" if state.press else "",
                press_text(state.press) if state.press else _no_press(state),
                note_title, note, note_button, "\n".join([NAME, *tip])[:127])


def _no_press(state) -> str:
    if state.connected and not state.old_running:
        return T("Ещё не было, можно нажать и проверить", "None yet, try the mute button")
    return T("Ещё не было", "None yet")


def _headset(state) -> tuple[str, str, str]:
    if state.receiver is False:
        status = T(f"Нужен USB-приёмник от {MODEL}. Другие наушники не поддерживаются.",
                   f"Plug in the USB receiver of {MODEL}. Other headsets are not supported.")
        if state.other:
            status += "\n" + T(f"Сейчас подключено: {state.other}.", f"Connected now: {state.other}.")
        return T("Приёмник не найден", "Receiver not found"), "bad", status
    if state.blocked:
        return (T("Приёмник не открывается", "Receiver does not open"), "bad",
                T("Возможно, его занимает другая программа. Попытки повторяются.",
                  "Another program may be holding it. Trying again every few seconds."))
    if state.connected:
        return T("Наушники подключены", "Headset connected"), "ok", T(f"Заряд {state.battery}%", f"Battery {state.battery}%")
    if state.connected is False:
        return (T("Наушники выключены", "Headset is off"), "off",
                T("Приёмник на месте, наушники не отвечают", "The receiver is plugged in, the headset does not answer"))
    return T("Поиск наушников", "Looking for the headset"), "off", T("Несколько секунд", "A few seconds")


def _old_version(state) -> tuple[str, str, str]:
    if state.old_running:
        return (T("Работает старая версия", "The old version is running"),
                T("Это скрипт на Python. Паузу сейчас ставит он, а эта программа только смотрит: вместе они мешали бы друг другу.",
                  "It is a Python script. It does the pausing now, and this program only watches: together they would "
                  "undo each other's work."),
                T("Перейти на эту версию", "Switch to this version"))
    if state.old_task:
        return (T("Осталось задание старой версии", "A task of the old version is left"),
                T("Задание «HyperX Mute Pause» в Планировщике снова запустит старый скрипт при входе в Windows.",
                  "The scheduled task \"HyperX Mute Pause\" will start the old script again when you sign in to Windows."),
                T("Удалить задание", "Remove the task"))
    return "", "", ""


def press_text(press: Press) -> str:
    """What came out of a press, short enough for one line of the window."""
    app = ", ".join(press.names) or T("Плеер", "The player")
    match press.result:
        case player.PAUSED:
            return T(f"Пауза: {app}", f"Paused {app}")
        case player.RESUMED:
            return T(f"Продолжено: {app}", f"Continued {app}")
        case player.NO_PLAYER:
            return T("Продолжать нечего: плеера нет", "Nothing to continue: no player")
        case player.ALREADY:
            return T(f"{app} уже играет", f"{app} is already playing")
        case player.REFUSED_PAUSE:
            return T(f"{app}: пауза не сработала", f"{app} did not pause")
        case player.REFUSED_PLAY:
            return T(f"{app}: не удалось продолжить", f"{app} did not continue")
        case player.NO_ANSWER:
            return T(f"{app} не отвечает", f"{app} did not answer")
        case player.ERROR:
            return T("Ошибка Windows, подробности в журнале", "Windows error, see the log")
        case headset.SWITCHED_OFF:
            return T("Ничего не играло", "Nothing was playing")
        case headset.REPEATED:
            return T("Повторное нажатие, пропущено", "Pressed again too soon, skipped")
        case headset.NOT_CONNECTED | headset.JUST_CONNECTED:
            return T("Не продолжено: наушники только включились", "Not continued: the headset just turned on")
        case headset.GOING_OFF:
            return T("Не продолжено: наушники выключаются", "Not continued: the headset is turning off")
        case headset.ROLLED_BACK:
            return T("Снова пауза: наушники выключились", "Paused again: the headset turned off")
        case headset.WATCHED:
            return T("Только замечено, без действий", "Only noticed, nothing done")
    return T("Проверка", "Checking")


def press_for_log(press: Press) -> str:
    """The same with the raw signal, the ids of the players and the times."""
    text = press_text(press)
    if press.apps and press.apps != press.names:
        text += f" ({', '.join(press.apps)})"
    match press.result:
        case headset.JUST_CONNECTED:
            text += T(f" (на связи {seconds(press.after)})", f" (connected for {seconds(press.after)})")
        case headset.NOT_CONNECTED:
            text += T(" (не на связи)", " (not connected)")
        case headset.GOING_OFF | headset.ROLLED_BACK:
            text += T(f" (не ответили через {seconds(press.after, 2)} после сигнала)",
                      f" (no answer {seconds(press.after, 2)} after the signal)")
    if press.detail:
        text += f" [{press.detail}]"
    microphone = T("микрофон выкл", "microphone muted") if press.muted else T("микрофон вкл", "microphone on")
    return T("кнопка", "button") + f" [{press.raw}] {microphone}: {text}"
