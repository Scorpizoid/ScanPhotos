#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which way up is a photo? Turns a sideways or upside-down photo upright by
the faces in it.

The photo is tried in all four orientations, and OpenCV's YuNet face detector
(a small neural network, models/face_detection_yunet_2023mar.onnx from
OpenCV's model zoo) looks for faces in each, on a large and a small copy
(group photos have small faces, close-ups one huge one). It finds faces
well only when they are about upright, so the orientation with the most
clear faces wins. Only sure faces count (0.90: on 57 real photos the true
faces scored 0.90-0.95 and the false ones mostly 0.72-0.89), and each must
have its eyes above its mouth. A photo with no clear faces (a landscape, a
baby lying down) is left as it is.

    orient.py PHOTO.jpg [...]       prints the turn each photo needs
    orient.py --apply PHOTO.jpg     turns them (saves over the file)

As a module: upright_turn(image) -> degrees counter-clockwise (0, 90, 180,
270) for PIL's image.rotate(deg, expand=True), or 0 when unsure.
"""
import os
import sys

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

MODEL = os.path.join(getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__))), 'models',
                     'face_detection_yunet_2023mar.onnx')     # _MEIPASS: inside the Windows .exe
LOOK_PX = (1280, 640)   # faces are looked for on copies this big (longest side)
MIN_SCORE = 0.90        # a face this sure counts
WIN_RATIO = 1.5         # the best orientation must beat the next by this much

_detector = None


def available():
    try:
        import cv2      # noqa: F401
    except ImportError:
        return False
    return os.path.exists(MODEL)


def _faces(rgb):
    """[(score, eyes_above_mouth, face width)] for an RGB numpy image."""
    import cv2
    global _detector
    h, w = rgb.shape[:2]
    if _detector is None:
        _detector = cv2.FaceDetectorYN.create(MODEL, '', (w, h), 0.6, 0.3, 500)
    _detector.setInputSize((w, h))
    _, found = _detector.detect(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    out = []
    for f in (found if found is not None else []):
        eyes_y = (f[5] + f[7]) / 2
        mouth_y = (f[11] + f[13]) / 2
        out.append((float(f[14]), bool(mouth_y > eyes_y), float(f[2])))
    return out


def scores(image):
    """{degrees: score} for the four orientations: the sum of the sure,
    right-way-up faces' confidences, on whichever copy size finds more."""
    image = image.convert('RGB')
    result = dict.fromkeys((0, 90, 180, 270), 0.0)
    for look in LOOK_PX:
        k = look / max(image.size)
        small = image.resize((max(1, int(image.width * k)), max(1, int(image.height * k))),
                             Image.Resampling.BILINEAR) if k < 1 else image
        for deg in result:
            turned = small.rotate(deg, expand=True) if deg else small
            faces = _faces(np.asarray(turned))
            result[deg] = max(result[deg], sum(s for s, upright, _ in faces
                                               if s >= MIN_SCORE and upright))
    return result


def upright_turn(image):
    """Degrees counter-clockwise that turn the photo upright; 0 when the
    faces don't say clearly."""
    s = scores(image)
    order = sorted(s, key=s.get, reverse=True)
    best, second = order[0], order[1]
    if s[best] < MIN_SCORE or s[best] < WIN_RATIO * s[second]:
        return 0
    return best


def main(argv):
    apply = '--apply' in argv
    files = [a for a in argv if a != '--apply']
    if not files:
        print(__doc__)
        return 2
    if not available():
        print('needs python3-opencv and %s' % MODEL)
        return 1
    for f in files:
        im = Image.open(f)
        s = scores(im)
        turn = upright_turn(im)
        print('%s: turn %d  (%s)' % (f, turn, ', '.join('%d: %.1f' % kv for kv in s.items())))
        if apply and turn:
            dpi = im.info.get('dpi')
            im.convert('RGB').rotate(turn, expand=True).save(
                f, quality=95, subsampling=0, **({'dpi': dpi} if dpi else {}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
