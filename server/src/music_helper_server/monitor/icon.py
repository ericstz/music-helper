"""The app icon, drawn with numpy: two beamed notes on the accent colour (web/src/index.css).

PNG for the Tk window and the web app (python -m music_helper_server.monitor.icon web/public),
ICO (PNG entries) for the desktop shortcut. No image library needed.
"""

import struct
import sys
import zlib
from pathlib import Path

import numpy as np
import numpy.typing as npt

ACCENT = (0x3F, 0xB6, 0xA8)
INK = (0x0F, 0x12, 0x17)
SS = 4  # supersampling for smooth edges


MASKABLE_SCALE = 0.72  # Android crops maskable icons to a circle of radius 0.4: keep the notes in


def render(size: int, maskable: bool = False) -> npt.NDArray[np.uint8]:
    """RGBA image, size x size. Maskable: square full-bleed background, notes in the safe zone."""
    n = size * SS
    gy, gx = (np.mgrid[0:n, 0:n] + 0.5) / n  # 0..1
    k = MASKABLE_SCALE if maskable else 1.0
    x, y = 0.5 + (gx - 0.5) / k, 0.5 + (gy - 0.5) / k  # note coordinates

    def rounded_square(r: float) -> npt.NDArray[np.bool_]:
        dx = np.maximum(np.abs(gx - 0.5) - (0.5 - r), 0)
        dy = np.maximum(np.abs(gy - 0.5) - (0.5 - r), 0)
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

    bg = np.ones_like(gx, dtype=bool) if maskable else rounded_square(0.22)
    note = (
        ellipse(0.33, 0.70, 0.105, 0.075)
        | ellipse(0.69, 0.62, 0.105, 0.075)
        | rect(0.405, 0.27, 0.465, 0.68)
        | rect(0.765, 0.215, 0.825, 0.60)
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


WEB_ICONS = {  # file -> (size, maskable): referenced by web/public/manifest.webmanifest
    "icons/icon-192.png": (192, False),
    "icons/icon-512.png": (512, False),
    "icons/maskable-512.png": (512, True),
    "icons/favicon-64.png": (64, False),
}


def write_web_icons(public: Path) -> list[Path]:
    written = []
    for name, (size, maskable) in WEB_ICONS.items():
        path = public / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png_bytes(render(size, maskable)))
        written.append(path)
    return written


if __name__ == "__main__":  # python -m music_helper_server.monitor.icon <web/public>
    for written in write_web_icons(Path(sys.argv[1] if len(sys.argv) > 1 else "../web/public")):
        print(f"wrote {written}")
