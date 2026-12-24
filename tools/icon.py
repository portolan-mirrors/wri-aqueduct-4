#!/usr/bin/env python3
"""Draw the catalog icon as a 64 px PNG: a water drop over five risk bands.

No third-party logo. stac-js rejects SVG icons, hence PNG.

    python3 tools/icon.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "catalog" / "_assets" / "icon.png"
S = 256  # drawn at 4x, saved at 64 px
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
bands = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(bands)
# The five baseline water stress classes, low to extremely high.
cols = ["#fef0d9", "#fdcc8a", "#fc8d59", "#d7301f", "#7f0000"]
h = S / len(cols)
for i, c in enumerate(cols):
    d.rectangle([0, i * h, S, (i + 1) * h], fill=c)
mask = Image.new("L", (S, S), 0)
m = ImageDraw.Draw(mask)
m.rounded_rectangle([0, 0, S - 1, S - 1], radius=48, fill=255)
img.paste(bands, (0, 0), mask)
d = ImageDraw.Draw(img)
# Drop: a circle with a triangle on top.
cx, cy, r = S // 2, 150, 62
d.polygon([(cx, 34), (cx - r + 6, cy - 18), (cx + r - 6, cy - 18)], fill="#0b4f8a")
d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#0b4f8a")
d.ellipse([cx - 30, cy - 18, cx - 12, cy + 16], fill="#7fb8e6")
img.resize((64, 64), Image.LANCZOS).save(OUT)
print(OUT)
