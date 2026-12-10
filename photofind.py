#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Find photos lying on a flatbed scan, straighten them and crop them out.

The photos lie on the glass with the lid closed, so the background is the
lid's white. Each photo is found on a 100 dpi copy of the scan as an area that
differs from that white or is brighter than it (photo paper usually is), is
outlined by an edge, or is outlined by the thin
dark shadow a photo's edge casts. That shadow is taken from the darkest pixel
of each block of the full scan, so a 1-pixel line still counts; it is what
finds a photo's own white border. The smallest rotated rectangle around each area
gives its tilt and size; each side is then moved onto the photo's real edge
in the full-resolution scan (refine_photo), and the photo is straightened and
cut out in one pass.

    photofind.py SCAN.jpg [DPI] [--out DIR] [--debug]

As a module: find_photos(image, dpi) -> [Photo], crop_photo(image, photo).
"""
import math
import os
import sys
from dataclasses import dataclass

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import ConvexHull

Image.MAX_IMAGE_PIXELS = None       # 1200 dpi A4 is 140 megapixels

DETECT_DPI = 100
MIN_SIDE_MM = 15                    # smaller things are dust, hairs, glass edges
MIN_AREA_MM2 = 600                  # a passport photo is 35 x 45 mm = 1575
COLOUR_STEP = 22                    # 0..255: a colour cast this far from the lid's counts as photo
SHADE_STEP = 45                     # plain darkening must be deeper than this: the lid itself
                                    # darkens 20-35 levels next to a photo (the photo lifts it)
EDGE_STEP = 18                      # Sobel strength (on a 0..255 scale) that counts as an outline
DARK_STEP = 24                      # a pixel this much darker than its surroundings (within
                                    # about 1 mm) is a photo's thin edge shadow
BRIGHT_STEP = 4.5                   # averaged, this many times the lid's own noise brighter
                                    # than the lid is photo paper (paper is usually whiter
                                    # than the lid sheet); never less than 3 levels
FRAME_MM = 1.0                      # ignore edges and shadows this close to the scan's border
INSET_MM = 0.25                     # cut this much off each side (the edge itself)
FALLBACK_MM = 0.35                  # extra trim on a side whose edge refine_photo can't see
REFINE_OUT_MM = 2.5                 # refine_photo looks this far outside the rough edge
REFINE_IN_MM = 6.0                  # and this far inside it for lid (3.4 mm of lid between
                                    # two photos stayed inside the rough edge on a real scan)
JUMP_IN_MM = 2.0                    # with no lid in view, edges are looked for only this far in
EDGE_JUMP = 30                      # brightness jump (0..255 over 0.2 mm) that is a photo edge
LID_DARKER = 45                     # lid next to a photo is at most this much darker than open lid
LID_TINT = 10                       # and its colour cast is within this of the lid's
LID_ROW = 0.75                      # a line along a side is lid if this share of it looks like lid
BORDER_MIN_MM = 1.5                 # lid-white this deep on all four sides,
BORDER_EVEN_MM = 2.5                # and this even, is the photo's own white border


@dataclass
class Photo:
    cx: float           # centre, full-resolution pixels
    cy: float
    w: float            # size along the photo's own sides, full-resolution pixels
    h: float
    angle: float        # degrees the photo is turned counter-clockwise on the glass
    fill: float         # area / rectangle area; well under 1 = photos touching?

    def corners(self):
        a = math.radians(self.angle)
        c, s = math.cos(a), math.sin(a)
        pts = []
        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            x, y = dx * self.w / 2, dy * self.h / 2
            # counter-clockwise on screen (y down) = x*c + y*s, -x*s + y*c
            pts.append((self.cx + x * c + y * s, self.cy - x * s + y * c))
        return pts


def _min_area_rect(points):
    """(cx, cy, w, h, angle_deg) of the smallest rectangle around points (x, y)."""
    hull = points[ConvexHull(points).vertices]
    best = None
    for i in range(len(hull)):
        e = hull[(i + 1) % len(hull)] - hull[i]
        theta = math.atan2(e[1], e[0])
        c, s = math.cos(theta), math.sin(theta)
        rot = np.array([[c, s], [-s, c]])            # turns the edge onto the x axis
        r = hull @ rot.T
        mn, mx = r.min(axis=0), r.max(axis=0)
        area = (mx[0] - mn[0]) * (mx[1] - mn[1])
        if best is None or area < best[0]:
            mid = (mn + mx) / 2
            centre = mid @ rot                       # back to image coordinates
            best = (area, centre[0], centre[1], mx[0] - mn[0], mx[1] - mn[1], theta)
    _, cx, cy, w, h, theta = best
    deg = math.degrees(theta)
    # the edge angle in image coordinates (y down) is clockwise on screen;
    # bring it to -45..45 so the photo stays the way it was laid down
    deg = -deg
    while deg > 45:
        deg -= 90
        w, h = h, w
    while deg <= -45:
        deg += 90
        w, h = h, w
    return cx, cy, w, h, deg


def lid_model(a):
    """The lid's brightness at every pixel (a smooth surface: the lamp is
    brighter in the middle) and its colour tint, fitted to the pixels that look
    like lid: light, even and of the lid's colour, refined a few times without
    the pixels that stand out. a: float RGB array."""
    lum = a.mean(axis=2)
    hgt, wid = lum.shape
    ys, xs = np.mgrid[0:hgt, 0:wid]
    x, y = xs / wid - 0.5, ys / hgt - 0.5
    terms = np.stack([np.ones_like(x), x, y, x * x, x * y, y * y,
                      x ** 3, x * x * y, x * y * y, y ** 3], axis=-1)
    grad = np.hypot(ndimage.sobel(lum, 0), ndimage.sobel(lum, 1)) / 8
    smooth = (grad < 6) & (lum > 120)
    # the lid's own colour: the commonest colour cast among smooth light
    # pixels. Not plain grey: the 5600F's lid came out nearly neutral one day
    # and yellowish (red +9, blue -11) the next, when 'colourless' found no
    # lid at all and bright lid passed for photo paper
    off = a - lum[..., None]
    tint0 = np.zeros(3, np.float32)
    if smooth.sum() > 100:
        rb = np.round(off[smooth][:, [0, 2]] / 2).astype(np.int32)
        vals, counts = np.unique(rb, axis=0, return_counts=True)
        r, b = vals[counts.argmax()] * 2.0
        tint0 = np.array([r, -r - b, b], np.float32)    # the three sum to 0
    rel = off - tint0
    chroma = rel.max(axis=2) - rel.min(axis=2)
    keep = (chroma < 14) & smooth
    keep[::2, :] = False                                # every other row is plenty
    bg = None
    spread = 2.0
    for _ in range(5):
        if keep.sum() < 0.02 * lum.size:
            break
        coef, *_ = np.linalg.lstsq(terms[keep], lum[keep], rcond=None)
        bg = terms @ coef
        resid = lum - bg
        spread = 1.4826 * np.median(np.abs(resid[keep]))
        keep &= np.abs(resid) < max(3.0, 3 * spread)
    fitted = bg is not None
    if not fitted:                                       # hardly any lid showing: one colour
        band = max(2, int(min(hgt, wid) * 0.03))
        edge_px = np.concatenate([lum[:band].ravel(), lum[-band:].ravel(),
                                  lum[:, :band].ravel(), lum[:, -band:].ravel()])
        bg = np.full_like(lum, np.median(edge_px))
        keep = np.abs(lum - bg) < 6
    hi = float(bg.max())
    if keep.any():
        # the surface is only known where lid shows; where photos cover the
        # glass it must not wander off (it did: down to 69 on a real scan)
        lo, hi = np.percentile(lum[keep], [1, 99])
        bg = np.clip(bg, lo - 2, hi + 2)
    tint = np.median(a[keep] - lum[keep][:, None], axis=0) if keep.any() else tint0
    # lid_top 255 when the surface couldn't be fitted: the 'brighter than the
    # lid' test needs to know the lid, or it marks the lid's brighter parts
    return bg, tint, float(spread), (float(hi) if fitted else 255.0)


def detection_mask(small, darkest, frame):
    """(mask, lid): boolean mask of 'not lid', and (darkest open lid
    brightness, lid colour tint) for refine_photo. small: block-averaged RGB
    array; darkest: the darkest luminance of each block; frame: border width
    (pixels) to ignore for edges and shadows."""
    a = small.astype(np.float32)
    bg, tint, spread, lid_top = lid_model(a)
    lum0 = a.mean(axis=2)
    cast = np.abs(a - lum0[..., None] - tint).max(axis=2)      # colour balance vs the lid's
    colour = (cast > COLOUR_STEP) | (lum0 < bg - SHADE_STEP)
    # brighter paper: brighter than the lid here, and than any lid on the scan
    # (where the lid is already full white, as on the CanoScan 5600F, this
    # never fires; the lid between photos, shaded and uncertain, can't pass)
    colour |= (lum0 > bg + max(3.0, BRIGHT_STEP * spread)) & (lum0 > lid_top + 1)
    lum = ndimage.gaussian_filter(lum0, 1.0)
    edge = np.hypot(ndimage.sobel(lum, 0), ndimage.sobel(lum, 1)) / 8 > EDGE_STEP
    around = ndimage.maximum_filter(lum0, size=5)                # brightest within ~1 mm
    dark = (around - darkest.astype(np.float32)) > DARK_STEP
    lines = edge | dark
    if frame > 0:
        lines[:frame] = lines[-frame:] = False
        lines[:, :frame] = lines[:, -frame:] = False
    mask = colour | lines
    mask = ndimage.binary_closing(mask, iterations=2)
    mask = ndimage.binary_fill_holes(mask)
    mask = ndimage.binary_opening(mask, iterations=2)
    return mask, (float(bg.min()), tint)


def reading_order(photos):
    """Rows from the top (photos whose heights overlap by a third share a row),
    each row left to right."""
    def span(p):
        ys = [y for _, y in p.corners()]
        return min(ys), max(ys)
    rows = []
    for p in sorted(photos, key=lambda p: span(p)[0]):
        top, bottom = span(p)
        for row in rows:
            rtop, rbottom = row[0]
            overlap = min(bottom, rbottom) - max(top, rtop)
            if overlap > min(bottom - top, rbottom - rtop) / 3:
                row[1].append(p)
                row[0] = (min(top, rtop), max(bottom, rbottom))
                break
        else:
            rows.append([(top, bottom), [p]])
    return [p for _, row in rows for p in sorted(row, key=lambda p: p.cx)]


def frame_box(lum, sdpi):
    """(top, bottom, left, right) widths of the dark strips along the scan's
    edges, where the scan area reaches past the glass (CanoScan 5600F: about
    1.5 mm on three sides), plus their soft inner edge. Measured on the lines
    where lid shows right after the strip, because photos laid against the
    glass edge continue the darkness; if photos cover a whole side, the
    narrowest tenth of the lines is used."""
    ref = np.percentile(lum, 90)
    limit = int(8 / 25.4 * sdpi)
    soft = int(round(0.8 / 25.4 * sdpi))
    depth = limit + soft + 6

    def side(block):                     # lines x depth, depth 0 = the scan's edge
        dark = block[:, :limit] < 0.5 * ref
        run = np.where(dark.all(axis=1), limit, np.argmin(dark, axis=1))
        idx = np.clip(run[:, None] + soft + np.arange(4)[None, :], 0, block.shape[1] - 1)
        after = np.take_along_axis(block, idx, axis=1).mean(axis=1)
        lid = after > 0.85 * ref
        if lid.sum() >= 5:
            width = int(np.median(run[lid]))
        else:
            width = int(np.percentile(run, 10))
        return width + soft if width > 0 else 0
    return (side(lum[:depth].T), side(lum[::-1][:depth].T),
            side(lum[:, :depth]), side(lum[:, ::-1][:, :depth]))


def split_merged(comp, min_px):
    """Photos lying close together can join through a narrow bridge. Erode
    until the area falls apart into two or more photo-sized pieces, then give
    every pixel to the nearest piece. One piece back = nothing to split."""
    for k in range(1, 26):
        er = ndimage.binary_erosion(comp, iterations=k)
        lab, n = ndimage.label(er)
        if n == 0:
            break
        if n < 2:
            continue
        sizes = ndimage.sum(er, lab, range(1, n + 1))
        big = [i + 1 for i, sz in enumerate(sizes) if sz >= min_px]
        if len(big) >= 2:
            seeds = np.zeros(lab.shape, np.int32)
            for j, b in enumerate(big, start=1):
                seeds[lab == b] = j
            _, (iy, ix) = ndimage.distance_transform_edt(seeds == 0, return_indices=True)
            owner = seeds[iy, ix] * comp
            return [owner == j for j in range(1, len(big) + 1)]
    return [comp]


def find_photos(image, dpi, debug_path=None):
    """Photos on a flatbed scan, in reading order."""
    factor = max(1, round(dpi / DETECT_DPI))
    image = image.convert('RGB')
    small = image.reduce(factor)
    sdpi = dpi / factor
    lum = np.asarray(image.convert('L'))
    hh, ww = small.height, small.width
    lum = lum[:hh * factor, :ww * factor]
    if lum.shape != (hh * factor, ww * factor):       # reduce() rounds up; pad with the last row/column
        lum = np.pad(lum, ((0, hh * factor - lum.shape[0]), (0, ww * factor - lum.shape[1])), mode='edge')
    darkest = lum.reshape(hh, factor, ww, factor).min(axis=(1, 3))
    small = np.asarray(small)
    top, bottom, left, right = frame_box(small.mean(axis=2), sdpi)
    small = small[top:hh - bottom, left:ww - right]
    darkest = darkest[top:hh - bottom, left:ww - right]
    frame = int(round(FRAME_MM / 25.4 * sdpi))
    mask, lid = detection_mask(small, darkest, frame)
    labels, n = ndimage.label(mask)
    mm = 25.4 / sdpi
    min_px = MIN_AREA_MM2 / (mm * mm)
    photos = []

    def measure(comp, oy, ox):
        """(Photo, fill) for one area, or None if it is too small."""
        if comp.sum() < min_px:
            return None
        edge = comp & ~ndimage.binary_erosion(comp)
        ys, xs = np.nonzero(edge)
        if len(xs) < 3:
            return None
        pts = np.column_stack([xs + ox + left + 0.5, ys + oy + top + 0.5]).astype(np.float64)
        try:
            cx, cy, w, h, ang = _min_area_rect(pts)
        except Exception:
            return None
        w += 1
        h += 1          # pixel centres -> pixel edges
        if min(w, h) * mm < MIN_SIDE_MM:
            return None
        fill = comp.sum() / max(w * h, 1)
        return Photo(cx * factor, cy * factor, w * factor, h * factor, ang, float(fill))

    for i, sl in enumerate(ndimage.find_objects(labels), start=1):
        work = [labels[sl] == i]
        while work:
            comp = work.pop()
            p = measure(comp, sl[0].start, sl[1].start)
            if p is None:
                continue
            if p.fill < 0.92:
                parts = split_merged(comp, min_px * 0.25)
                if len(parts) > 1:
                    work.extend(parts)
                    continue
            photos.append(p)
    photos = reading_order([refine_photo(image, p, dpi, lid) for p in photos])
    if debug_path:
        dbg = Image.fromarray((mask * 255).astype(np.uint8))
        dbg.save(debug_path)
    return photos


def _affine(photo, origin, along, inward):
    """PIL AFFINE data mapping strip pixel (i, j) to the scan: (i, j) is
    origin + i*along + j*inward in the photo's own coordinates (u right, v
    down, from its top left corner), turned by the photo's angle."""
    a = math.radians(photo.angle)
    c, s = math.cos(a), math.sin(a)

    def to_img(u, v):                      # photo coordinates -> scan
        x, y = u - photo.w / 2, v - photo.h / 2
        return photo.cx + x * c + y * s, photo.cy - x * s + y * c
    x0, y0 = to_img(*origin)
    xa, ya = to_img(origin[0] + along[0], origin[1] + along[1])
    xi, yi = to_img(origin[0] + inward[0], origin[1] + inward[1])
    return (xa - x0, xi - x0, x0, ya - y0, yi - y0, y0)


def _lid_edge(lidrow, mo, px):
    """Depth (row of a side's strip, outside -> inside) where lid gives way to
    photo, or None. Lid: a run of lid lines (0.3 mm); photo: then 0.5 mm with
    hardly any. Of several such places the outermost one not far outside the
    rough edge (mo) wins: the rough edge lies outside the photo more often
    than inside it, and beyond the lid may lie a white border."""
    r, q = max(2, int(0.3 * px)), max(3, int(0.5 * px))
    lr = lidrow.astype(np.float32)
    cands = [e for e in range(r, len(lr) - q + 1)
             if lidrow[e - 1] and not lidrow[e]
             and lr[e - r:e].mean() >= 0.8 and lr[e:e + q].mean() <= 0.2]
    if not cands:
        return None
    near = [e for e in cands if e >= mo - 0.5 * px]
    return near[0] if near else cands[-1]


def refine_photo(image, photo, dpi, lid=None):
    """Move each side of a roughly found photo onto its real edge in the
    full-resolution scan. Across each side, lines that look like lid (light,
    the lid's colour) are walked through until the photo starts; the sharpest
    brightness jump there is the edge. Lid-white found about equally deep on
    all four sides is the photo's own white border instead, and stays. A side
    with no lid in view (against another photo or the glass edge) takes the
    sharpest jump near the rough edge; one with no clear jump either (a white
    border without a shadow) is pulled in by FALLBACK_MM.
    lid: (darkest open lid brightness, colour tint)."""
    px = dpi / 25.4
    mo, mi = int(REFINE_OUT_MM * px), int(REFINE_IN_MM * px)
    ji = int(JUMP_IN_MM * px)
    k = max(1, int(round(0.1 * px)))
    near = max(1, int(round(0.25 * px)))
    w, h = photo.w, photo.h
    sides = {   # origin (outer start of the strip), along, inward, side length
        'top': ((0.1 * w, -mo), (1, 0), (0, 1), w),
        'bottom': ((0.1 * w, h + mo), (1, 0), (0, -1), w),
        'left': ((-mo, 0.1 * h), (0, 1), (1, 0), h),
        'right': ((w + mo, 0.1 * h), (0, 1), (-1, 0), h),
    }
    step = max(1, int(dpi // 600))                    # every pixel is not needed along a side
    by_jump, by_lid = {}, {}
    for name, (origin, along, inward, length) in sides.items():
        n = max(8, int(0.8 * length / step))
        al = (along[0] * step, along[1] * step)
        strip = image.transform((n, mo + mi), Image.Transform.AFFINE,
                                _affine(photo, origin, al, inward),
                                resample=Image.Resampling.BILINEAR, fillcolor=(0, 0, 0))
        a = np.asarray(strip, np.float32)
        lum = a.mean(axis=2)
        prof = np.median(lum, axis=1)                 # one value per depth
        jump = np.zeros_like(prof)
        jump[k:-k] = np.abs(prof[2 * k:] - prof[:-2 * k])
        j = int(np.argmax(jump[:mo + ji]))
        if jump[j] >= EDGE_JUMP:
            by_jump[name] = j - mo                    # > 0: the edge is inside the rough one
        else:
            by_jump[name] = FALLBACK_MM * px
        e = None
        if lid is not None:
            floor, tint = lid
            cast = np.abs(a - lum[..., None] - np.asarray(tint, np.float32)).max(axis=2)
            looks = (lum >= floor - LID_DARKER) & (cast <= LID_TINT)
            e = _lid_edge(looks.mean(axis=1) >= LID_ROW, mo, px)
        if e is not None:
            lo, hi = max(0, e - near), min(len(jump), e + near + 1)
            j = lo + int(np.argmax(jump[lo:hi]))
            by_lid[name] = (j if jump[j] >= EDGE_JUMP / 2 else e) - mo
    # lid-white on all four sides, about equally wide: a white border, which
    # looks just like lid; keep it, and find its outer edge by brightness jumps
    deep = [by_lid.get(n) for n in sides]
    border = (None not in deep and min(deep) >= BORDER_MIN_MM * px
              and max(deep) - min(deep) <= BORDER_EVEN_MM * px)
    shift = by_jump if border else {n: by_lid.get(n, by_jump[n]) for n in sides}
    t, b, l, r = shift['top'], shift['bottom'], shift['left'], shift['right']
    nw, nh = w - l - r, h - t - b
    if nw < w * 0.8 or nh < h * 0.8:                  # something odd: keep the rough rectangle
        l = r = t = b = FALLBACK_MM * px
        nw, nh = w - l - r, h - t - b
    cu, cv = (l + w - r) / 2, (t + h - b) / 2       # new centre in the old photo coordinates
    a = math.radians(photo.angle)
    x, y = cu - w / 2, cv - h / 2
    return Photo(photo.cx + x * math.cos(a) + y * math.sin(a),
                 photo.cy - x * math.sin(a) + y * math.cos(a),
                 nw, nh, photo.angle, photo.fill)


def crop_photo(image, photo, dpi):
    """The photo cut out of the full scan, straightened in one pass,
    INSET_MM trimmed off each side."""
    inset = INSET_MM / 25.4 * dpi
    w = max(1, int(round(photo.w - 2 * inset)))
    h = max(1, int(round(photo.h - 2 * inset)))
    data = _affine(photo, ((photo.w - w) / 2, (photo.h - h) / 2), (1, 0), (0, 1))
    return image.transform((w, h), Image.Transform.AFFINE, data,
                           resample=Image.Resampling.BICUBIC, fillcolor=(255, 255, 255))


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description='Cut photos out of a flatbed scan.')
    ap.add_argument('scan')
    ap.add_argument('dpi', nargs='?', type=float, help='scan resolution (default: from the file, else 300)')
    ap.add_argument('--out', default='.')
    ap.add_argument('--debug', action='store_true', help='also write the detection mask')
    a = ap.parse_args(argv)
    img = Image.open(a.scan)
    dpi = a.dpi or (img.info.get('dpi') or (300, 300))[0] or 300
    img = img.convert('RGB')
    base = os.path.splitext(os.path.basename(a.scan))[0]
    photos = find_photos(img, dpi, os.path.join(a.out, base + '-mask.png') if a.debug else None)
    for n, p in enumerate(photos, start=1):
        out = os.path.join(a.out, '%s-%d.jpg' % (base, n))
        crop_photo(img, p, dpi).save(out, quality=95, subsampling=0, dpi=(dpi, dpi))
        print('%s  %.0f x %.0f mm, turned %.1f deg, fill %.2f' % (
            out, p.w / dpi * 25.4, p.h / dpi * 25.4, p.angle, p.fill))
    if not photos:
        print('no photos found')
    return 0 if photos else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
