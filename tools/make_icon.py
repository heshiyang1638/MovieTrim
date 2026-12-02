"""Convert app/assets/icon-source.png straight into app/assets/app.ico.

No tile, no recolouring: the user's artwork is used as-is, padded to a square
transparent canvas. Frames are written as BMP/DIB because Windows Explorer
ignores PNG frames in the RT_ICON resources of an .exe.
"""

from __future__ import annotations

import os
import struct

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "app", "assets")
SOURCE = os.path.join(ASSETS, "icon-source.png")

SIZES = [16, 24, 32, 48, 64, 128, 256]
MASTER = 256


def _square(image: Image.Image) -> Image.Image:
    art = image.convert("RGBA")
    box = art.getbbox()
    if box:
        art = art.crop(box)
    side = max(art.width, art.height)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.alpha_composite(art, ((side - art.width) // 2, (side - art.height) // 2))
    return canvas


def _dib_frame(image: Image.Image) -> bytes:
    w, h = image.size
    pixels = image.convert("RGBA").load()
    xor = bytearray()
    for y in range(h - 1, -1, -1):
        for x in range(w):
            r, g, b, a = pixels[x, y]
            xor += bytes((b, g, r, a))
    stride = ((w + 31) // 32) * 4
    mask = bytearray(stride * h)
    for y in range(h):
        my = h - 1 - y
        for x in range(w):
            if pixels[x, y][3] < 128:
                mask[my * stride + x // 8] |= 0x80 >> (x % 8)
    header = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0,
                         len(xor) + len(mask), 0, 0, 0, 0)
    return header + bytes(xor) + bytes(mask)


def write_ico(path: str, images: list[Image.Image]) -> None:
    frames = [_dib_frame(im) for im in images]
    offset = 6 + 16 * len(frames)
    directory = bytearray()
    for size, frame in zip(SIZES, frames):
        code = 0 if size >= 256 else size
        directory += struct.pack("<BBBBHHII", code, code, 0, 0, 1, 32,
                                 len(frame), offset)
        offset += len(frame)
    with open(path, "wb") as fp:
        fp.write(struct.pack("<HHH", 0, 1, len(frames)))
        fp.write(directory)
        fp.write(b"".join(frames))


def main():
    art = _square(Image.open(SOURCE))

    def render(size: int) -> Image.Image:
        return art.resize((size, size), Image.Resampling.LANCZOS)

    render(MASTER).save(os.path.join(ASSETS, "app.png"))
    ico = os.path.join(ASSETS, "app.ico")
    write_ico(ico, [render(s) for s in SIZES])
    print("written", ico, "sizes", SIZES, "bytes", os.path.getsize(ico))


if __name__ == "__main__":
    main()
