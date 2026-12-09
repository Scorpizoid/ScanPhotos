#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Brighten dark or faded photo scans: a copy next to each file, NAME-bright.jpg.

Levels: each colour channel is stretched so its darkest 0.1 % becomes black
and its brightest 0.2 % near-white (this also takes out a colour cast in the
blacks and the yellowing of the whites); then the midtones are lifted with a
gamma curve. The original file is never changed.

    brighten.py PHOTO.jpg [PHOTO2.jpg ...] [--gamma 1.4]
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

LOW_PCT = 0.1           # this share of each channel becomes black
HIGH_PCT = 99.8         # and above this, near-white
WHITE = 0.97            # the brightest stays just below full white (no blown highlights)


def brighten(image, gamma=1.4):
    """The image with levels stretched per channel and midtones lifted."""
    image = image.convert('RGB')
    small = np.asarray(image.reduce(4) if min(image.size) > 400 else image, np.float32) / 255
    v = np.arange(256, dtype=np.float32) / 255
    luts = []
    for c in range(3):
        lo, hi = np.percentile(small[..., c], [LOW_PCT, HIGH_PCT])
        x = np.clip((v - lo) / max(hi - lo, 1e-3) * WHITE, 0, 1) ** (1 / gamma)
        luts.extend((x * 255 + 0.5).astype(np.uint8).tolist())
    return image.point(luts)


def main(argv):
    ap = argparse.ArgumentParser(description='Brighten dark or faded photo scans (writes NAME-bright.jpg).')
    ap.add_argument('files', nargs='+')
    ap.add_argument('--gamma', type=float, default=1.4, help='midtone lift; 1 = levels only (default 1.4)')
    a = ap.parse_args(argv)
    for f in a.files:
        im = Image.open(f)
        dpi = im.info.get('dpi')
        out = os.path.splitext(f)[0] + '-bright.jpg'
        kw = {'dpi': dpi} if dpi else {}
        brighten(im, a.gamma).save(out, quality=95, subsampling=0, **kw)
        print(out)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
