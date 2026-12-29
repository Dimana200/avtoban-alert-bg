"""site/pins.webp: all the map's pins in one picture (29.12, Anima's own drawings).

Usage: python3 tools/pins/build.py <folder with NN.png>   (1254x1254, transparent; the pictures are in the project's files)
A cell is 46 x 56 CSS px at 3x: the pin is 42 wide, its tip is exactly in the middle of the bottom edge. The order of the
cells is ORDER; karta.js (PIN_AT) has the same list.
"""
import os
import sys

import numpy as np
from PIL import Image

ORDER = "01 02 03 04 05 06 07 08 09 10 11 12 16 17 18 19 23 24 25 26 28 29 31 32 33 34 35 36 37 39 40".split()
K, W, H, PIN, COLS = 3, 46, 56, 42, 8

src = sys.argv[1]
rows = -(-len(ORDER) // COLS)
sheet = Image.new("RGBA", (COLS * W * K, rows * H * K))
for i, n in enumerate(ORDER):
    im = Image.open(os.path.join(src, n + ".png")).convert("RGBA")
    a = np.asarray(im)[..., 3] > 128
    ys, xs = np.where(a)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    tip = np.where(a[y1 - 6])[0].mean() - x0
    w, h = PIN * K, round((y1 - y0) * PIN * K / (x1 - x0))
    pin = im.crop((x0, y0, x1, y1)).resize((w, h), Image.LANCZOS)
    left = round(W * K / 2 - tip * w / (x1 - x0))
    assert 0 <= left <= W * K - w and h <= H * K, (n, left, h)
    sheet.paste(pin, (i % COLS * W * K + left, i // COLS * H * K + H * K - h))
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "site", "pins.webp")
sheet.save(out, quality=90, method=6, alpha_quality=95)
print(sheet.size, os.path.getsize(out), "bytes")
