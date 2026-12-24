"""Shows the signals of a HyperX headset. Helps to add another model to the program, see README.

  python hid_listen.py                   the HyperX devices that are connected
  python hid_listen.py --all             all HID devices
  python hid_listen.py 03F0:05B7         the signals of this device for 2 minutes
  python hid_listen.py 03F0:05B7 30      ... for 30 seconds

With --lang=ru it speaks Russian. It only listens, nothing is sent to the device.
"""
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parent / "lib"))

import hid  # noqa: E402

from mutepause.headset import MODELS, hex_bytes  # noqa: E402
from mutepause.lang import T, set_language  # noqa: E402

KNOWN = {(model.vid, model.pid) for model in MODELS}


def devices(everything: bool) -> dict[tuple[int, int], list[dict]]:
    """Every device with its channels. Without "everything" only those with HyperX in the name."""
    found: dict[tuple[int, int], list[dict]] = {}
    for info in hid.enumerate():
        if everything or "hyperx" in f"{info['manufacturer_string']} {info['product_string']}".lower():
            found.setdefault((info["vendor_id"], info["product_id"]), []).append(info)
    return found


def show_list(everything: bool) -> None:
    found = devices(everything)
    for (vid, pid), channels in found.items():
        known = T("  (программа его знает)", "  (the program knows it)") if (vid, pid) in KNOWN else ""
        print(f"{vid:04X}:{pid:04X}  {channels[0]['product_string'] or '?'}{known}")
        for info in channels:
            print(f"    {channel(info)}")
    if not found:
        print(T("Устройств HyperX не видно. Все устройства: python hid_listen.py --all",
                "No HyperX devices found. To see all devices: python hid_listen.py --all"))
        return
    vid, pid = next(iter(found))
    print(T(f"\nСлушать устройство: python hid_listen.py {vid:04X}:{pid:04X}",
            f"\nTo listen to a device: python hid_listen.py {vid:04X}:{pid:04X}"))


def channel(info: dict) -> str:
    return f"page {info['usage_page']:04X} usage {info['usage']:04X}"


def listen(vid: int, pid: int, duration: float) -> None:
    opened = []
    for info in hid.enumerate(vid, pid):
        device = hid.device()
        try:
            device.open_path(info["path"])
        except OSError as error:  # Windows keeps mice and keyboards for itself
            print(T("не открывается", "does not open") + f": {channel(info)} ({error})")
            continue
        device.set_nonblocking(True)
        opened.append((channel(info), device))
        print(T("слушаю", "listening") + f": {channel(info)}")
    if not opened:
        print(T("Такого устройства нет.", "There is no such device."))
        return
    print(T(f"\nНажми кнопку микрофона несколько раз, потом выключи и включи наушники. Это займёт до {duration:.0f} с.\n",
            f"\nPress the microphone button a few times, then switch the headset off and on. Stops after {duration:.0f} s.\n"), flush=True)
    end = time.monotonic() + duration
    while time.monotonic() < end:
        quiet = True
        for name, device in opened:
            data = device.read(64)
            if data:
                quiet = False
                used = max((i for i, byte in enumerate(data) if byte), default=0) + 1
                print(f"{datetime.now():%H:%M:%S.%f}"[:-3] + f"  {name}  {hex_bytes(bytes(data), max(8, used))}", flush=True)
        if quiet:
            time.sleep(0.005)
    print(T("Готово.", "Done."))


def main(arguments: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # a console that cannot show Russian must not stop it
    set_language("ru" if "--lang=ru" in arguments else "en")
    plain = [argument for argument in arguments if not argument.startswith("--")]
    numbers = [argument for argument in plain if ":" in argument]
    times = [argument for argument in plain if ":" not in argument]
    try:
        duration = float(times[0]) if times else 120.0
        vid, pid = (int(part, 16) for part in numbers[0].split(":")) if numbers else (MODELS[0].vid, MODELS[0].pid)
    except ValueError:
        print(__doc__)
        return 2
    if plain:
        listen(vid, pid, duration)
    else:
        show_list("--all" in arguments)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        pass
