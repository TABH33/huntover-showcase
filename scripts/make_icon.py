"""Draws the HuntOver mark (white bold "HØ" in a coral circle) and writes the .ico/.png files.

Needs Pillow (dev only): python scripts/make_icon.py
"""

import io
import struct
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

CORAL = (242, 92, 84, 255)
WHITE = (255, 255, 255, 255)
FONT = Path("C:/Windows/Fonts/arialbd.ttf")
ICON_SIZES = (16, 32, 48, 64, 128, 256)
SUPERSAMPLE = 8
TEXT_WIDTH_SHARE = 0.66
SMALL_TEXT_WIDTH_SHARE = 0.78
SMALL_SIZE = 32
ROOT = Path(__file__).resolve().parent.parent


def draw_mark(size: int) -> Image.Image:
    canvas = size * SUPERSAMPLE
    image = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((0, 0, canvas - 1, canvas - 1), fill=CORAL)
    share = SMALL_TEXT_WIDTH_SHARE if size <= SMALL_SIZE else TEXT_WIDTH_SHARE
    font_size = canvas // 2
    font = ImageFont.truetype(str(FONT), font_size)
    width = draw.textlength("H\u00d8", font=font)
    font = ImageFont.truetype(str(FONT), int(font_size * canvas * share / width))
    draw.text((canvas / 2, canvas / 2), "H\u00d8", font=font, fill=WHITE, anchor="mm")
    return image.resize((size, size), Image.LANCZOS)


def png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def write_ico(path: Path, sizes: tuple[int, ...]) -> None:
    entries = [(size, png_bytes(draw_mark(size))) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = len(header) + 16 * len(entries)
    directory = b""
    for size, data in entries:
        directory += struct.pack(
            "<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset
        )
        offset += len(data)
    path.write_bytes(header + directory + b"".join(data for _, data in entries))


def main() -> None:
    (ROOT / "assets").mkdir(exist_ok=True)
    write_ico(ROOT / "assets" / "huntover.ico", ICON_SIZES)
    draw_mark(512).save(ROOT / "assets" / "huntover.png")
    draw_mark(64).save(ROOT / "frontend" / "public" / "favicon.png")


if __name__ == "__main__":
    main()
