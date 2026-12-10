# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks photofind on made-up scans (no scanner needed):

1. five photos on a 300 dpi A4 lid: one with a white border, one passport
   size, tilted 0-7 degrees, one against the glass edge. Each must come out
   the right size (within 1 mm), straight (0.4 degrees) and with its content;
2. the same with uneven lamp light, dust and a hair: still five photos;
3. an empty lid with the same light and dust: no photos;
4. scan 2 with a yellowish lid (red +9, blue -11, as a real CanoScan 5600F
   scan had): still the five photos, each within 1.5 mm of its size (the
   white-bordered one may lose its border, as under uneven light in 2).

    python tests/test_synthetic.py      exit code 0 = all passed
"""
import math
import os
import random
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import photofind as pf                                    # noqa: E402

DPI = 300
mm = lambda v: int(round(v / 25.4 * DPI))                 # noqa: E731


def photo(wmm, hmm, seed, border=0, light=False):
    w, h = mm(wmm), mm(hmm)
    r = random.Random(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    base = np.stack([120 + 80 * np.sin(xx / (40 + seed)), 100 + 60 * np.cos(yy / 55.0),
                     90 + 50 * np.sin((xx + yy) / 70.0)], -1)
    if light:
        base = base * 0.3 + 170
    im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for _ in range(12):
        x, y = r.randrange(w), r.randrange(h)
        s = r.randrange(20, 200)
        d.ellipse([x, y, x + s, y + s], fill=(r.randrange(256), r.randrange(256), r.randrange(256)))
    if border:
        b = mm(border)
        framed = Image.new('RGB', (w, h), (250, 250, 248))
        framed.paste(im.crop((b, b, w - b, h - b)), (b, b))
        im = framed
    return im


def lay(scan, im, cxmm, cymm, ang):
    rot = im.convert('RGBA').rotate(ang, resample=Image.Resampling.BICUBIC, expand=True)
    alpha = rot.split()[3]
    shadow = Image.new('RGBA', rot.size, (150, 150, 150, 255))     # the thin shadow an edge casts
    sh_alpha = alpha.filter(ImageFilter.MaxFilter(5)).point(lambda v: 90 if v > 0 else 0)
    x, y = mm(cxmm) - rot.width // 2, mm(cymm) - rot.height // 2
    scan.paste(shadow, (x + 1, y + 1), sh_alpha)
    scan.paste(rot, (x, y), alpha)


TRUTH = [   # w, h, centre x, centre y (mm), angle, photo options
    (100, 150, 60, 85, 0.0, {}),
    (90, 90, 160, 60, 3.0, {'border': 5}),
    (127, 89, 75, 218, -7.0, {}),
    (35, 45, 180, 150, 1.2, {'light': True}),
    (60, 80, 180, 245, 0.0, {}),       # its right side at x = 210 mm: against the glass edge
]


def main():
    ok = True
    out = tempfile.mkdtemp(prefix='scanphotos-test-')
    rng = np.random.default_rng(1)
    W, H = mm(210), mm(297)
    scan = Image.fromarray(np.clip(rng.normal(246, 2.0, (H, W, 3)), 0, 255).astype(np.uint8))
    originals = []
    for i, (w, h, cx, cy, a, kw) in enumerate(TRUTH):
        im = photo(w, h, i + 3, **kw)
        originals.append(im)
        lay(scan, im, cx, cy, a)

    found = pf.find_photos(scan, DPI)
    print('1. clean lid: %d photos (want %d)' % (len(found), len(TRUTH)))
    ok &= len(found) == len(TRUTH)
    for p in found:
        cxmm, cymm = p.cx / DPI * 25.4, p.cy / DPI * 25.4
        t = min(range(len(TRUTH)), key=lambda k: (TRUTH[k][2] - cxmm) ** 2 + (TRUTH[k][3] - cymm) ** 2)
        w, h, tcx, tcy, ta, _ = TRUTH[t]
        crop = pf.crop_photo(scan, p, DPI)
        ref = originals[t].resize(crop.size)
        m = 6                                   # leave out the outer pixels (edge shadow, resampling)
        diff = np.abs(np.asarray(crop, np.float32)[m:-m, m:-m] - np.asarray(ref, np.float32)[m:-m, m:-m]).mean()
        wmm, hmm = crop.width / DPI * 25.4, crop.height / DPI * 25.4
        tol = 1.5 if t == 4 else 1.0           # photo 5 is partly under the glass edge
        good = (abs(wmm - w) < tol and abs(hmm - h) < tol and wmm <= w + 0.2 and hmm <= h + 0.2
                and abs(p.angle - ta) < 0.4 and diff < 12)
        ok &= good
        print('   photo %d: %.1f x %.1f mm (truth %d x %d), angle %.2f (truth %.1f), centre off %.1f mm, '
              'content diff %.1f  %s' % (t + 1, wmm, hmm, w, h, p.angle, ta,
                                          math.hypot(cxmm - tcx, cymm - tcy), diff, 'OK' if good else 'BAD'))
        crop.save(os.path.join(out, 'crop-%d.jpg' % (t + 1)), quality=90)

    # 2. lamp fall-off (lid up to 14 levels darker at the sides and bottom), dust and a hair
    base = np.asarray(scan, np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    fall = 14 * (np.abs(xx / W - 0.5) * 2) ** 2 + 8 * (yy / H) ** 3
    hard = Image.fromarray(np.clip(base - fall[..., None], 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(hard)
    rng = np.random.default_rng(5)
    for _ in range(40):
        x, y, s = int(rng.integers(0, W)), int(rng.integers(0, H)), int(rng.integers(1, 5))
        d.ellipse([x, y, x + s, y + s], fill=(60, 60, 60))
    hx, hy = mm(30), mm(283)
    d.line([(hx + i, hy + int(6 * np.sin(i / 40))) for i in range(0, mm(60), 4)], fill=(40, 35, 30), width=2)
    n = len(pf.find_photos(hard, DPI))
    print('2. uneven light + dust + hair: %d photos (want 5)' % n)
    ok &= n == 5

    # 3. empty lid with the same light and dust
    empty = Image.fromarray(np.clip(np.random.default_rng(2).normal(246, 2, (H, W, 3)) - fall[..., None],
                                    0, 255).astype(np.uint8))
    d = ImageDraw.Draw(empty)
    for _ in range(40):
        x, y = int(rng.integers(0, W)), int(rng.integers(0, H))
        d.ellipse([x, y, x + 3, y + 3], fill=(60, 60, 60))
    n = len(pf.find_photos(empty, DPI))
    print('3. empty lid: %d photos (want 0)' % n)
    ok &= n == 0

    # 4. the whole of scan 2 warmer: the lid comes out yellowish, as it did on
    # a real scan, where the lid wasn't recognised and bright lid passed for photo
    warm = Image.fromarray(np.clip(np.asarray(hard, np.float32) * np.array([1.037, 1.0, 0.955]),
                                   0, 255).astype(np.uint8))
    found = pf.find_photos(warm, DPI)
    good = len(found) == len(TRUTH)
    for p in found:
        cxmm, cymm = p.cx / DPI * 25.4, p.cy / DPI * 25.4
        t = min(range(len(TRUTH)), key=lambda k: (TRUTH[k][2] - cxmm) ** 2 + (TRUTH[k][3] - cymm) ** 2)
        w, h = TRUTH[t][:2]
        sizes = [(w, h)]
        if TRUTH[t][5].get('border'):
            # its white border is only 4 levels brighter than the lid: under
            # uneven or tinted light it passes for lid (so did the old code)
            b = 2 * TRUTH[t][5]['border']
            sizes.append((w - b, h - b))
        wmm, hmm = p.w / DPI * 25.4, p.h / DPI * 25.4
        fits = any(abs(wmm - sw) < 1.5 and abs(hmm - sh) < 1.5 for sw, sh in sizes)
        good &= fits
        print('   photo %d: %.1f x %.1f mm (truth %d x %d)  %s' % (t + 1, wmm, hmm, w, h, 'OK' if fits else 'BAD'))
    print('4. yellowish lid: %d photos (want 5) %s' % (len(found), 'OK' if good else 'BAD'))
    ok &= good

    print('crops in', out)
    print('ALL OK' if ok else 'PROBLEMS')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
