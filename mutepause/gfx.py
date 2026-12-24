"""Smooth shapes with GDI+, which is a part of Windows: cards, switches and the icon of the program."""
import ctypes
from ctypes import wintypes as w

gdiplus = ctypes.WinDLL("gdiplus")
_POINTER, _REAL, _OUT = ctypes.c_void_p, ctypes.c_float, ctypes.POINTER(ctypes.c_void_p)


class StartupInput(ctypes.Structure):
    _fields_ = [("GdiplusVersion", w.UINT), ("DebugEventCallback", _POINTER),
                ("SuppressBackgroundThread", w.BOOL), ("SuppressExternalCodecs", w.BOOL)]


class BitmapData(ctypes.Structure):
    _fields_ = [("Width", w.UINT), ("Height", w.UINT), ("Stride", w.INT), ("PixelFormat", w.INT),
                ("Scan0", _POINTER), ("Reserved", ctypes.c_size_t)]


for _name, _arguments in {
    "GdiplusStartup": [ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(StartupInput), _POINTER],
    "GdipCreateFromHDC": [w.HDC, _OUT],
    "GdipGetImageGraphicsContext": [_POINTER, _OUT],
    "GdipDeleteGraphics": [_POINTER],
    "GdipSetSmoothingMode": [_POINTER, ctypes.c_int],
    "GdipSetPixelOffsetMode": [_POINTER, ctypes.c_int],
    "GdipCreateSolidFill": [w.DWORD, _OUT],
    "GdipDeleteBrush": [_POINTER],
    "GdipCreatePen1": [w.DWORD, _REAL, ctypes.c_int, _OUT],
    "GdipSetPenStartCap": [_POINTER, ctypes.c_int],
    "GdipSetPenEndCap": [_POINTER, ctypes.c_int],
    "GdipSetPenLineJoin": [_POINTER, ctypes.c_int],
    "GdipDeletePen": [_POINTER],
    "GdipCreatePath": [ctypes.c_int, _OUT],
    "GdipAddPathArc": [_POINTER, _REAL, _REAL, _REAL, _REAL, _REAL, _REAL],
    "GdipAddPathLine": [_POINTER, _REAL, _REAL, _REAL, _REAL],
    "GdipClosePathFigure": [_POINTER],
    "GdipDeletePath": [_POINTER],
    "GdipFillPath": [_POINTER, _POINTER, _POINTER],
    "GdipDrawPath": [_POINTER, _POINTER, _POINTER],
    "GdipCreateBitmapFromScan0": [w.INT, w.INT, w.INT, w.INT, _POINTER, _OUT],
    "GdipCreateBitmapFromHBITMAP": [w.HBITMAP, w.HPALETTE, _OUT],
    "GdipCreateHICONFromBitmap": [_POINTER, _OUT],
    "GdipBitmapLockBits": [_POINTER, ctypes.POINTER(w.RECT), w.UINT, w.INT, ctypes.POINTER(BitmapData)],
    "GdipBitmapUnlockBits": [_POINTER, ctypes.POINTER(BitmapData)],
    "GdipSaveImageToFile": [_POINTER, w.LPCWSTR, _POINTER, _POINTER],
    "GdipDisposeImage": [_POINTER],
}.items():
    getattr(gdiplus, _name).argtypes = _arguments

ARGB = 0x26200A  # PixelFormat32bppARGB
PNG = ctypes.create_string_buffer(bytes.fromhex("06F47C55041AD3119A730000F81EF32E"), 16)  # the PNG encoder
ANTIALIAS, HALF_PIXEL, PIXELS, ROUND = 4, 4, 2, 2

_token = ctypes.c_size_t()
gdiplus.GdiplusStartup(ctypes.byref(_token), ctypes.byref(StartupInput(1)), None)


def _new(function, *arguments) -> ctypes.c_void_p:
    result = ctypes.c_void_p()
    status = function(*arguments, ctypes.byref(result))
    if status:
        raise OSError(f"GDI+ error {status} in {function.__name__}")
    return result


def _argb(color: int, alpha: float) -> int:
    return round(alpha * 255) << 24 | color


class Canvas:
    """Coordinates are in pixels, a whole number is the edge between two pixels. Colours are 0xRRGGBB."""

    def __init__(self, target) -> None:
        self.target = target  # a device context, or a Bitmap

    def __enter__(self):
        if isinstance(self.target, Bitmap):
            self.graphics = _new(gdiplus.GdipGetImageGraphicsContext, self.target.handle)
        else:
            self.graphics = _new(gdiplus.GdipCreateFromHDC, self.target)
        gdiplus.GdipSetSmoothingMode(self.graphics, ANTIALIAS)
        gdiplus.GdipSetPixelOffsetMode(self.graphics, HALF_PIXEL)
        return self

    def __exit__(self, *_) -> None:
        gdiplus.GdipDeleteGraphics(self.graphics)

    def _fill(self, path, color: int, alpha: float) -> None:
        brush = _new(gdiplus.GdipCreateSolidFill, _argb(color, alpha))
        gdiplus.GdipFillPath(self.graphics, brush, path)
        gdiplus.GdipDeleteBrush(brush)

    def _draw(self, path, color: int, alpha: float, width: float) -> None:
        pen = _new(gdiplus.GdipCreatePen1, _argb(color, alpha), width, PIXELS)
        gdiplus.GdipSetPenStartCap(pen, ROUND)
        gdiplus.GdipSetPenEndCap(pen, ROUND)
        gdiplus.GdipSetPenLineJoin(pen, ROUND)
        gdiplus.GdipDrawPath(self.graphics, pen, path)
        gdiplus.GdipDeletePen(pen)

    def box(self, x: float, y: float, width: float, height: float, radius: float,
            fill: int | None = None, line: int | None = None, thick: float = 1.0, alpha: float = 1.0) -> None:
        """A rounded rectangle. The line stays inside of it."""
        if fill is not None:
            path = self._round(x, y, width, height, radius)
            self._fill(path, fill, alpha)
            gdiplus.GdipDeletePath(path)
        if line is not None:
            half = thick / 2
            path = self._round(x + half, y + half, width - thick, height - thick, radius - half)
            self._draw(path, line, alpha, thick)
            gdiplus.GdipDeletePath(path)

    @staticmethod
    def _round(x: float, y: float, width: float, height: float, radius: float):
        path = _new(gdiplus.GdipCreatePath, 0)
        d = max(0.01, min(2 * radius, width, height))
        for left, top, angle in ((x, y, 180), (x + width - d, y, 270), (x + width - d, y + height - d, 0), (x, y + height - d, 90)):
            gdiplus.GdipAddPathArc(path, left, top, d, d, angle, 90)
        gdiplus.GdipClosePathFigure(path)
        return path

    def dot(self, x: float, y: float, size: float, fill: int) -> None:
        """A circle around (x, y)."""
        self.box(x - size / 2, y - size / 2, size, size, size / 2, fill)

    def headphones(self, x: int, y: int, size: int, color: int, alpha: float = 1.0) -> None:
        """The sign of the program: headphones with a pause sign between them. Everything is put on
        whole pixels, so that it stays sharp in the smallest sizes."""
        thick = max(2, round(size * 0.092))
        edge = round(size * 0.125 - thick / 2) + thick / 2  # the middle of the band
        low = y + round(size * 0.62)
        path = _new(gdiplus.GdipCreatePath, 0)
        gdiplus.GdipAddPathLine(path, x + edge, low, x + edge, y + size / 2)
        gdiplus.GdipAddPathArc(path, x + edge, y + edge, size - 2 * edge, size - 2 * edge, 180, 180)
        gdiplus.GdipAddPathLine(path, x + size - edge, y + size / 2, x + size - edge, low)
        self._draw(path, color, alpha, thick)
        gdiplus.GdipDeletePath(path)
        left = edge + thick / 2 + max(1, round(size * 0.04))
        width, top, bottom = round(size * 0.21), round(size * 0.42), round(size * 0.88)
        for bar in (left, size - left - width):
            self.box(x + bar, y + top, width, bottom - top, size * 0.045, color, alpha=alpha)


class Bitmap:
    """A transparent picture in memory."""

    def __init__(self, width: int, height: int) -> None:
        self.width, self.height = width, height
        self.handle = _new(gdiplus.GdipCreateBitmapFromScan0, width, height, 0, ARGB, None)

    def icon(self) -> int:
        """An HICON. The caller destroys it."""
        return _new(gdiplus.GdipCreateHICONFromBitmap, self.handle).value

    def pixels(self) -> bytes:
        """Rows from top to bottom, 4 bytes for a pixel: blue, green, red, alpha."""
        data = BitmapData()
        area = w.RECT(0, 0, self.width, self.height)  # GDI+ reads it as x, y, width, height
        gdiplus.GdipBitmapLockBits(self.handle, ctypes.byref(area), 1, ARGB, ctypes.byref(data))
        rows = b"".join(ctypes.string_at(data.Scan0 + y * data.Stride, self.width * 4) for y in range(self.height))
        gdiplus.GdipBitmapUnlockBits(self.handle, ctypes.byref(data))
        return rows

    def save(self, path) -> None:
        save_png(self.handle, path)

    def close(self) -> None:
        gdiplus.GdipDisposeImage(self.handle)


def save_png(image, path) -> None:
    status = gdiplus.GdipSaveImageToFile(image, str(path), PNG, None)
    if status:
        raise OSError(f"GDI+ error {status}: could not save {path}")


def save_gdi_bitmap(bitmap: int, path) -> None:
    """Saves an HBITMAP as PNG."""
    image = _new(gdiplus.GdipCreateBitmapFromHBITMAP, bitmap, None)
    save_png(image, path)
    gdiplus.GdipDisposeImage(image)


def app_icon(size: int) -> Bitmap:
    """The icon of the program: the sign on a dark tile, visible on light and on dark."""
    picture = Bitmap(size, size)
    with Canvas(picture) as canvas:
        canvas.box(0, 0, size, size, size * 0.2, 0x2E2E2E)
        if size >= 32:
            canvas.box(0, 0, size, size, size * 0.2, line=0x606060, thick=max(1.0, size / 96))
        margin = 0 if size < 24 else round(size * 0.085) if size < 32 else round(size * 0.15)
        canvas.headphones(margin, margin, size - 2 * margin, 0xF5F5F5)
    return picture


def tray_icon(size: int, dark: bool, bright: bool) -> Bitmap:
    """Only the sign, like the other icons near the clock. Pale while there is no headset."""
    picture = Bitmap(size, size)
    with Canvas(picture) as canvas:
        canvas.headphones(0, 0, size, 0xFFFFFF if dark else 0x1B1B1B, 1.0 if bright else 0.45)
    return picture
