# SPDX-License-Identifier: GPL-3.0-or-later
"""Makes a made-up flatbed scan (300 dpi A4, three tilted 'photos' on a white
lid) for build.bat's self-test of the finished .exe.  make_sample.py OUT.jpg"""
import sys

import numpy as np
from PIL import Image, ImageDraw

DPI = 300
mm = lambda v: int(round(v / 25.4 * DPI))      # noqa: E731
rng = np.random.default_rng(7)
W, H = mm(210), mm(297)
lid = np.clip(rng.normal(247, 2.0, (H, W, 3)) + np.array([1, 0, -10]), 0, 255).astype(np.uint8)
scan = Image.fromarray(lid)
for wmm, hmm, cx, cy, ang, seed in ((100, 150, 60, 85, 0.0, 1), (127, 89, 80, 228, -6.0, 2), (60, 80, 165, 75, 3.0, 3)):
    w, h = mm(wmm), mm(hmm)
    yy, xx = np.mgrid[0:h, 0:w]
    base = np.stack([120 + 80 * np.sin(xx / (40 + seed * 7)), 100 + 60 * np.cos(yy / 55.0),
                     90 + 50 * np.sin((xx + yy) / 70.0)], -1)
    im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    r = np.random.default_rng(seed)
    for _ in range(10):
        x, y, s = int(r.integers(w)), int(r.integers(h)), int(r.integers(20, 200))
        d.ellipse([x, y, x + s, y + s], fill=tuple(int(c) for c in r.integers(0, 256, 3)))
    rot = im.convert('RGBA').rotate(ang, resample=Image.Resampling.BICUBIC, expand=True)
    scan.paste(rot, (mm(cx) - rot.width // 2, mm(cy) - rot.height // 2), rot.split()[3])
scan.save(sys.argv[1], quality=92, dpi=(DPI, DPI))
print('wrote', sys.argv[1])
