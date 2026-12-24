"""Draws app.ico for the .exe with the same code that draws the icon of the window: python tools/make_icon.py"""
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mutepause import gfx  # noqa: E402

SIZES = (16, 20, 24, 32, 40, 48, 64, 256)


def frame(size: int) -> bytes:
    picture = gfx.app_icon(size)
    if size == 256:  # the big one is a PNG, as Windows recommends
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "icon.png")
            picture.save(path)
            return path.read_bytes()
    pixels = picture.pixels()
    rows = [pixels[start:start + size * 4] for start in range(0, len(pixels), size * 4)]
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    mask = bytes((size + 31) // 32 * 4 * size)  # the alpha channel does the work, the old mask stays empty
    return header + b"".join(reversed(rows)) + mask


def main() -> None:
    frames = [frame(size) for size in SIZES]
    offset = 6 + 16 * len(SIZES)
    entries = b""
    for size, data in zip(SIZES, frames):
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    (ROOT / "app.ico").write_bytes(struct.pack("<HHH", 0, 1, len(SIZES)) + entries + b"".join(frames))
    print("app.ico", [len(data) for data in frames])


if __name__ == "__main__":
    main()
