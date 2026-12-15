"""Слушает все HID-каналы HyperX Cloud III Wireless и печатает каждый пришедший отчёт.

Запуск: python hid_listen.py [секунд]
"""
import sys
import time
from datetime import datetime

import hid

VID, PID = 0x03F0, 0x05B7
duration = float(sys.argv[1]) if len(sys.argv) > 1 else 120

devices = []
for info in hid.enumerate(VID, PID):
    label = f"page=0x{info['usage_page']:04X} usage=0x{info['usage']:04X} iface={info['interface_number']}"
    try:
        d = hid.device()
        d.open_path(info["path"])
        d.set_nonblocking(True)
        devices.append((label, d))
        print(f"открыт:    {label}", flush=True)
    except OSError as e:
        print(f"не открыт: {label} ({e})", flush=True)

print(f"слушаю {duration:.0f} с...", flush=True)
end = time.time() + duration
while time.time() < end:
    got = False
    for label, d in devices:
        data = d.read(64)
        if data:
            got = True
            ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            print(f"{ts}  {label}  {' '.join(f'{b:02X}' for b in data)}", flush=True)
    if not got:
        time.sleep(0.005)
print("готово", flush=True)
