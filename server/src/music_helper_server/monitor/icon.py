"""The app icon, drawn with numpy: two beamed notes on the accent colour (web/src/index.css).

PNG for the Tk window, ICO (PNG entries) for the desktop shortcut. No image library needed.
"""

import struct
import zlib

import numpy as np
import numpy.typing as npt

ACCENT = (0x3F, 0xB6, 0xA8)
INK = (0x0F, 0x12, 0x17)
SS = 4  # supersampling for smooth edges


def render(size: int) -> npt.NDArray[np.uint8]:
    """RGBA image, size x size."""
    n = size * SS
    y, x = (np.mgrid[0:n, 0:n] + 0.5) / n  # 0..1

    def rounded_square(r: float) -> npt.NDArray[np.bool_]:
        dx = np.maximum(np.abs(x - 0.5) - (0.5 - r), 0)
        dy = np.maximum(np.abs(y - 0.5) - (0.5 - r), 0)
        return np.asarray(dx**2 + dy**2 <= r**2)

    def ellipse(cx: float, cy: float, rx: float, ry: float) -> npt.NDArray[np.bool_]:
        # note heads lean like printed ones
        c, s = np.cos(-0.45), np.sin(-0.45)
        u = (x - cx) * c - (y - cy) * s
        v = (x - cx) * s + (y - cy) * c
        return np.asarray((u / rx) ** 2 + (v / ry) ** 2 <= 1)

    def rect(x0: float, y0: float, x1: float, y1: float) -> npt.NDArray[np.bool_]:
        return np.asarray((x >= x0) & (x <= x1) & (y >= y0) & (y <= y1))

    def beam(x0: float, y0: float, x1: float, y1: float, h: float) -> npt.NDArray[np.bool_]:
        top = y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        return np.asarray((x >= x0) & (x <= x1) & (y >= top) & (y <= top + h))

    bg = rounded_square(0.22)
    note = (
        ellipse(0.33, 0.70, 0.105, 0.075)
        | ellipse(0.69, 0.62, 0.105, 0.075)
        | rect(0.405, 0.27, 0.465, 0.68)
        | rect(0.765, 0.19, 0.825, 0.60)
        | beam(0.405, 0.27, 0.825, 0.19, 0.11)
    )
    rgba = np.zeros((n, n, 4), np.float32)
    rgba[bg, :3] = ACCENT
    rgba[bg & note, :3] = INK
    rgba[bg, 3] = 255
    # average SS x SS blocks (premultiplied, so edges blend with transparency)
    rgba[..., :3] *= rgba[..., 3:4] / 255
    small = rgba.reshape(size, SS, size, SS, 4).mean(axis=(1, 3))
    alpha = small[..., 3:4]
    small[..., :3] = np.where(alpha > 0, small[..., :3] * 255 / np.maximum(alpha, 1e-6), 0)
    return np.asarray(np.clip(np.round(small), 0, 255).astype(np.uint8))


def png_bytes(rgba: npt.NDArray[np.uint8]) -> bytes:
    h, w, _ = rgba.shape
    raw = b"".join(b"\x00" + rgba[row].tobytes() for row in range(h))  # filter 0 per row

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def ico_bytes(sizes: tuple[int, ...] = (16, 24, 32, 48, 64, 256)) -> bytes:
    images = [png_bytes(render(s)) for s in sizes]
    out = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    for s, img in zip(sizes, images, strict=True):
        out += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(img), offset)
        offset += len(img)
    return out + b"".join(images)
