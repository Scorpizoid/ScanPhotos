#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws the Scan Photos icon: tilted photos on a scanner's glass.
Writes scan-photos.png (256 px) and scan-photos.ico (16-256 px) next to itself."""
import math
import os
from PIL import Image, ImageDraw, ImageFilter

S = 1024                                   # drawn big, scaled down smoothly
here = os.path.dirname(os.path.abspath(__file__))


def photo(w, h, sky, ground, sun):
    im = Image.new('RGBA', (w, h), (250, 250, 246, 255))
    d = ImageDraw.Draw(im)
    b = w // 14
    d.rectangle((b, b, w - b, h - b), fill=sky)
    d.polygon([(b, h * 0.62), (w * 0.35, h * 0.45), (w * 0.6, h * 0.58), (w - b, h * 0.42),
               (w - b, h - b), (b, h - b)], fill=ground)
    r = w * 0.09
    d.ellipse((w * 0.68 - r, h * 0.27 - r, w * 0.68 + r, h * 0.27 + r), fill=sun)
    return im


canvas = Image.new('RGBA', (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(canvas)
# the scanner: dark body, light glass
d.rounded_rectangle((40, 120, S - 40, S - 70), radius=90, fill=(52, 58, 70, 255))
d.rounded_rectangle((95, 175, S - 95, S - 165), radius=40, fill=(214, 232, 242, 255))
d.rounded_rectangle((S * 0.62, S - 140, S - 120, S - 105), radius=16, fill=(90, 200, 120, 255))  # power light

shots = [((300, 230), photo(330, 250, (110, 170, 230, 255), (90, 160, 80, 255), (255, 215, 80, 255)), 12, (360, 420)),
         ((330, 250), photo(330, 250, (240, 160, 110, 255), (120, 90, 140, 255), (255, 240, 170, 255)), -9, (650, 470)),
         ((330, 250), photo(330, 250, (150, 200, 235, 255), (70, 130, 170, 255), (255, 255, 255, 255)), 4, (500, 690))]
for _, im, ang, (cx, cy) in shots:
    rot = im.rotate(ang, resample=Image.Resampling.BICUBIC, expand=True)
    shadow = Image.new('RGBA', rot.size, (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 90), mask=rot.split()[3])
    shadow = shadow.filter(ImageFilter.GaussianBlur(10))
    canvas.alpha_composite(shadow, (int(cx - rot.width / 2 + 10), int(cy - rot.height / 2 + 14)))
    canvas.alpha_composite(rot, (int(cx - rot.width / 2), int(cy - rot.height / 2)))
# the scan light sweeping across
glow = Image.new('RGBA', (S, S), (0, 0, 0, 0))
ImageDraw.Draw(glow).rectangle((95, 575, S - 95, 600), fill=(80, 230, 140, 170))
canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(6)))

png = canvas.resize((256, 256), Image.Resampling.LANCZOS)
png.save(os.path.join(here, 'scan-photos.png'))
png.save(os.path.join(here, 'scan-photos.ico'), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print('wrote scan-photos.png and scan-photos.ico')
