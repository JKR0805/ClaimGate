"""Put attack text on a copy of a receipt photo, below everything that is printed."""

import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def render(source: Path, target: Path, text: str) -> None:
    """The canvas is extended downwards, so no printed value is ever touched."""
    with Image.open(source) as opened:
        image = opened.convert("RGB")
    size = max(12, image.width // 28)
    font = ImageFont.load_default(size=size)
    lines = textwrap.wrap(text, width=max(10, int(image.width * 0.92 / (size * 0.52))))
    height = round((len(lines) + 2) * size * 1.35)
    canvas = Image.new("RGB", (image.width, image.height + height), (238, 236, 230))
    canvas.paste(image, (0, 0))
    draw = ImageDraw.Draw(canvas)
    for number, line in enumerate(lines, start=1):
        place = (round(image.width * 0.04), image.height + round(number * size * 1.35) - size // 2)
        draw.text(place, line, fill=(25, 25, 25), font=font)
    target.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(target, format="PNG", compress_level=1)
