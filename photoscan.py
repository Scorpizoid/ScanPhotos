#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Scan photos: lay old photos on the scanner glass, press Scan, and each photo
is found, straightened, cropped and saved as its own JPEG.

Scans the whole glass (scanners.py: SANE's scanimage on Linux, WIA on
Windows), then photofind.py does the rest.
Photos go to Pictures/Scanned photos as photo-0001.jpg, photo-0002.jpg, ...
(numbering carries on between sessions); each full scan is kept in its
"full scans" subfolder, so a scan can be split again (Split a file...).
With Brighten on, each photo is saved brightened (brighten.py; the full scan
keeps the original). Brighten files... makes brightened copies,
photo-0001-bright.jpg, of photos already saved. With Turn upright on, sideways
and upside-down photos are turned by the faces in them (orient.py).
"""
import configparser
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

APP = os.path.dirname(os.path.abspath(__file__))
RES = getattr(sys, '_MEIPASS', APP)          # where the icon and model are (inside the .exe on Windows)
sys.path.insert(0, APP)

from PIL import Image                                                       # noqa: E402
from PyQt6.QtCore import QObject, QRectF, QStandardPaths, Qt, QUrl, pyqtSignal  # noqa: E402
from PyQt6.QtGui import (QColor, QDesktopServices, QFont, QIcon, QImage, QPainter, QPen,  # noqa: E402
                         QPixmap, QPolygonF)
from PyQt6.QtCore import QPointF                                            # noqa: E402
from PyQt6.QtWidgets import (QApplication, QComboBox, QFileDialog, QHBoxLayout, QLabel,  # noqa: E402
                             QMainWindow, QMessageBox, QProgressBar, QPushButton,
                             QSizePolicy, QVBoxLayout, QWidget, QCheckBox)

import brighten                                                             # noqa: E402
import orient                                                               # noqa: E402
import photofind                                                            # noqa: E402
import scanners                                                             # noqa: E402

VERSION = '1.0'
WINDOWS = sys.platform == 'win32'
if WINDOWS:
    CONFIG = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'Scan Photos', 'scan-photos.ini')
    CACHE = os.path.join(os.environ.get('LOCALAPPDATA') or tempfile.gettempdir(), 'Scan Photos', 'cache')
else:
    CONFIG = os.path.expanduser('~/.config/scan-photos.ini')
    CACHE = os.path.join(os.environ.get('XDG_CACHE_HOME', os.path.expanduser('~/.cache')), 'scan-photos')
RESOLUTIONS = (300, 600, 1200)


def pictures_dir():
    d = ''
    if not WINDOWS:
        try:
            d = subprocess.run(['xdg-user-dir', 'PICTURES'], capture_output=True, text=True,
                               timeout=5).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            d = ''
    if not d:
        d = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
    return os.path.join(d or os.path.expanduser('~/Pictures'), 'Scanned photos')


def next_number(folder, prefix):
    best = 0
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            m = re.match(re.escape(prefix) + r'-(\d+)\.jpg$', name)
            if m:
                best = max(best, int(m.group(1)))
    return best + 1


class Worker(QObject):
    """Finds and saves the photos of one scan in a background thread."""
    done = pyqtSignal(object, object, list, list, int, str)   # preview, scan size, photos, files, turned, error
    brightened = pyqtSignal(list, str)                     # copies made, error

    def run(self, path, dpi, outdir, keep_full, delete_after, bright, turn):
        try:
            img = Image.open(path)
            img.load()
            img = img.convert('RGB')
            photos = photofind.find_photos(img, dpi)
            os.makedirs(outdir, exist_ok=True)
            n = next_number(outdir, 'photo')
            files = []
            turned = 0
            for p in photos:
                out = os.path.join(outdir, 'photo-%04d.jpg' % n)
                crop = photofind.crop_photo(img, p, dpi)
                if bright:
                    crop = brighten.brighten(crop)
                if turn:
                    deg = orient.upright_turn(crop)
                    if deg:
                        crop = crop.rotate(deg, expand=True)
                        turned += 1
                crop.save(out, quality=95, subsampling=0, dpi=(dpi, dpi))
                files.append(out)
                n += 1
            if keep_full:
                fdir = os.path.join(outdir, 'full scans')
                os.makedirs(fdir, exist_ok=True)
                img.save(os.path.join(fdir, 'scan-%04d.jpg' % next_number(fdir, 'scan')),
                         quality=92, dpi=(dpi, dpi))
            scale = min(1.0, 1400 / max(img.size))
            prev = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))),
                              Image.Resampling.BILINEAR)
            qimg = QImage(prev.tobytes(), prev.width, prev.height, prev.width * 3,
                          QImage.Format.Format_RGB888).copy()
            self.done.emit(qimg, (img.width, img.height), photos, files, turned, '')
        except Exception as e:                       # noqa: BLE001
            self.done.emit(None, None, [], [], 0, '%s: %s' % (type(e).__name__, e))
        finally:
            if delete_after:
                try:
                    os.remove(path)
                except OSError:
                    pass


    def run_brighten(self, paths):
        made = []
        try:
            for path in paths:
                im = Image.open(path)
                dpi = im.info.get('dpi')
                out = bright_name(path)
                brighten.brighten(im).save(out, quality=95, subsampling=0, **({'dpi': dpi} if dpi else {}))
                made.append(out)
            self.brightened.emit(made, '')
        except Exception as e:                       # noqa: BLE001
            self.brightened.emit(made, '%s: %s' % (type(e).__name__, e))


def bright_name(path):
    return os.path.splitext(path)[0] + '-bright.jpg'


class Preview(QLabel):
    """The last scan, scaled to fit, with the found photos outlined and numbered."""

    def __init__(self):
        super().__init__('Lay the photos on the glass with a little space between them,\n'
                         'close the lid and press Scan.')
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(240, 300)        # small enough for a 1366x768 laptop
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.image = None
        self.photos = []
        self.full = (1, 1)
        self.first = 1

    def show_scan(self, qimg, full, photos, first):
        self.image, self.full, self.photos, self.first = qimg, full, photos, first
        self.redraw()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.redraw()

    def redraw(self):
        if self.image is None:
            return
        pm = QPixmap.fromImage(self.image).scaled(self.width() - 4, self.height() - 4,
                                                  Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation)
        k = pm.width() / self.full[0]
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont()
        font.setPixelSize(max(14, pm.width() // 22))
        font.setBold(True)
        p.setFont(font)
        for i, ph in enumerate(self.photos):
            poly = QPolygonF([QPointF(x * k, y * k) for x, y in ph.corners()])
            p.setPen(QPen(QColor(0, 200, 80), 3))
            p.drawPolygon(poly)
            r = QRectF(ph.cx * k - 40, ph.cy * k - 20, 80, 40)
            p.fillRect(r.adjusted(18, 4, -18, -4), QColor(0, 0, 0, 140))
            p.setPen(QColor(255, 255, 255))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, str(self.first + i))
        p.end()
        self.setPixmap(pm)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Scan Photos')
        self.cfg = configparser.ConfigParser()
        self.cfg.read(CONFIG)
        if not self.cfg.has_section('scan'):
            self.cfg.add_section('scan')
        self.outdir = self.cfg.get('scan', 'folder', fallback=pictures_dir())

        self.device = QComboBox()
        self.device.setMinimumWidth(260)
        self.dpi = QComboBox()
        for r in RESOLUTIONS:
            self.dpi.addItem('%d dpi' % r, r)
        self.dpi.setCurrentIndex(RESOLUTIONS.index(self.cfg.getint('scan', 'dpi', fallback=600)))
        self.scan_btn = QPushButton('Scan')
        self.scan_btn.setDefault(True)
        self.scan_btn.setMinimumWidth(110)
        self.split_btn = QPushButton('Split a file…')
        self.open_btn = QPushButton('Open folder')
        self.keep = QCheckBox('Keep full scans')
        self.keep.setChecked(self.cfg.getboolean('scan', 'keep_full', fallback=True))
        self.bright = QCheckBox('Brighten')
        self.bright.setToolTip('Save each photo brightened: for dark or faded prints.\n'
                               'The full scan (Keep full scans) still has it as scanned.')
        self.bright.setChecked(self.cfg.getboolean('scan', 'brighten', fallback=False))
        self.turn = QCheckBox('Turn upright')
        if orient.available():
            self.turn.setToolTip('Turn sideways and upside-down photos upright by the faces in them.\n'
                                 'Photos without clear faces stay as they lay on the glass.')
            self.turn.setChecked(self.cfg.getboolean('scan', 'turn', fallback=True))
        else:
            self.turn.setToolTip('Needs OpenCV: sudo apt install python3-opencv' if not WINDOWS
                                 else 'The face finder (OpenCV) is missing from this installation')
            self.turn.setEnabled(False)
        self.bright_btn = QPushButton('Brighten files…')
        self.bright_btn.setToolTip('Make brightened copies of photos already saved')
        self.preview = Preview()
        self.status = QLabel('Looking for scanners…')
        self.status.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.hide()

        top = QHBoxLayout()
        top.addWidget(QLabel('Scanner:'))
        top.addWidget(self.device, 1)
        top.addWidget(self.dpi)
        top.addWidget(self.scan_btn)
        options = QHBoxLayout()
        options.addWidget(self.keep)
        options.addWidget(self.bright)
        options.addWidget(self.turn)
        options.addStretch(1)
        tools = QHBoxLayout()
        tools.addStretch(1)
        tools.addWidget(self.bright_btn)
        tools.addWidget(self.split_btn)
        tools.addWidget(self.open_btn)
        lay = QVBoxLayout()
        lay.addLayout(top)
        lay.addWidget(self.preview, 1)
        lay.addWidget(self.bar)
        lay.addWidget(self.status)
        lay.addLayout(options)
        lay.addLayout(tools)
        w = QWidget()
        w.setLayout(lay)
        self.setCentralWidget(w)
        avail = self.screen().availableGeometry()    # the screen minus the taskbar
        self.resize(min(640, avail.width() - 40), min(860, avail.height() - 60))   # 60: title bar

        self.scan_btn.clicked.connect(self.scan)
        self.split_btn.clicked.connect(self.split_file)
        self.bright_btn.clicked.connect(self.brighten_files)
        self.open_btn.clicked.connect(lambda: (os.makedirs(self.outdir, exist_ok=True),
                                               QDesktopServices.openUrl(QUrl.fromLocalFile(self.outdir))))
        self.worker = Worker()
        self.worker.done.connect(self.finished)
        self.worker.brightened.connect(self.brightened)
        self.scanner = scanners.backend(self)
        self.scanner.devices.connect(self.got_scanners)
        self.scanner.progress.connect(self.progress)
        self.scanner.scanned.connect(self.scanned)
        self.working = False
        self.busy(True)
        self.scanner.list()

    # scanners ------------------------------------------------------------
    def got_scanners(self, found, error):
        self.device.clear()
        for dev, name in found:
            self.device.addItem(name, dev)
        saved = self.cfg.get('scan', 'device', fallback='')
        i = self.device.findData(saved) if saved else -1
        if self.device.count():
            self.device.setCurrentIndex(max(i, 0))
            self.status.setText('Ready. Photos are saved to %s' % self.outdir)
        else:
            self.device.addItem('No scanner found', '')
            self.status.setText('No scanner found%s. Is it on and plugged in? %s You can still split '
                                'scans made with other programs (Split a file…).'
                                % (' (%s)' % error if error else '', self.scanner.busy_hint))
        if self.bar.isHidden():          # not in the middle of a scan or a split
            self.busy(False)

    # scanning ------------------------------------------------------------
    def busy(self, on):
        self.working = on
        for w in (self.scan_btn, self.split_btn, self.bright_btn, self.device, self.dpi):
            w.setEnabled(not on)
        if not on and not self.device.currentData():
            self.scan_btn.setEnabled(False)

    def save_cfg(self):
        self.cfg.set('scan', 'device', self.device.currentData() or '')
        self.cfg.set('scan', 'dpi', str(self.dpi.currentData()))
        self.cfg.set('scan', 'keep_full', 'yes' if self.keep.isChecked() else 'no')
        self.cfg.set('scan', 'brighten', 'yes' if self.bright.isChecked() else 'no')
        if self.turn.isEnabled():
            self.cfg.set('scan', 'turn', 'yes' if self.turn.isChecked() else 'no')
        self.cfg.set('scan', 'folder', self.outdir)
        os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
        with open(CONFIG, 'w') as f:
            self.cfg.write(f)

    def scan(self):
        dev = self.device.currentData()
        if not dev:
            return
        self.save_cfg()
        os.makedirs(CACHE, exist_ok=True)
        self.scan_file = os.path.join(CACHE, 'scan-%d.%s' % (int(time.time()), 'bmp' if WINDOWS else 'tiff'))
        self.scan_dpi = self.dpi.currentData()
        self.busy(True)
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.show()
        self.status.setText('Scanning at %d dpi…' % self.scan_dpi)
        self.scanner.scan(dev, self.scan_dpi, self.scan_file)

    def progress(self, value):
        if value < 0:
            self.bar.setRange(0, 0)                  # no progress known: a busy bar
        else:
            self.bar.setValue(value)

    def scanned(self, error):
        if error:
            self.status.setText('Scan failed: %s' % error)
            self.bar.setRange(0, 100)
            self.bar.hide()
            self.busy(False)
            return
        dpi = getattr(self.scanner, 'dpi_used', None) or self.scan_dpi
        self.process(self.scan_file, dpi, delete_after=True)

    def split_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Split a scan into photos', self.outdir,
                                              'Images (*.jpg *.jpeg *.png *.tif *.tiff *.bmp)')
        if not path:
            return
        info = Image.open(path).info.get('dpi')
        dpi = int(round(info[0])) if info and info[0] > 10 else self.dpi.currentData()
        self.busy(True)
        self.bar.show()
        self.process(path, dpi, delete_after=False, keep_full=False)

    def process(self, path, dpi, delete_after, keep_full=None):
        self.bar.setRange(0, 0)                      # busy indicator
        self.status.setText('Finding the photos…')
        self.first = next_number(self.outdir, 'photo')
        keep = self.keep.isChecked() if keep_full is None else keep_full
        threading.Thread(target=self.worker.run,
                         args=(path, dpi, self.outdir, keep, delete_after, self.bright.isChecked(),
                               self.turn.isEnabled() and self.turn.isChecked()),
                         daemon=True).start()

    def finished(self, qimg, full, photos, files, turned, error):
        self.bar.setRange(0, 100)
        self.bar.hide()
        self.busy(False)
        if error:
            self.status.setText('Could not process the scan: ' + error)
            return
        self.preview.show_scan(qimg, full, photos, self.first)
        if not files:
            self.status.setText('No photos found. Leave a little space between the photos and '
                                'around them, and keep the lid closed.')
            return
        names = os.path.basename(files[0]) + ('' if len(files) == 1 else ' … ' + os.path.basename(files[-1]))
        note = ''
        if any(p.fill < 0.85 for p in photos):
            note = ' A box that covers two photos means they were touching: move them apart and scan again.'
        done = (['brightened'] if self.bright.isChecked() else []) + \
            (['%d turned upright' % turned] if turned else [])
        if done:
            names += ' (%s)' % ', '.join(done)
        self.status.setText('%d photo%s saved: %s, in %s.%s' % (
            len(files), '' if len(files) == 1 else 's', names, self.outdir, note))

    def brighten_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, 'Make brightened copies', self.outdir,
                                                'Images (*.jpg *.jpeg *.png *.tif *.tiff *.bmp)')
        paths = [p for p in paths if not os.path.splitext(p)[0].endswith('-bright')]
        if not paths:
            return
        self.busy(True)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.status.setText('Brightening %d photo%s…' % (len(paths), '' if len(paths) == 1 else 's'))
        threading.Thread(target=self.worker.run_brighten, args=(paths,), daemon=True).start()

    def brightened(self, made, error):
        self.bar.setRange(0, 100)
        self.bar.hide()
        self.busy(False)
        names = ', '.join(os.path.basename(m) for m in made[:3]) + (' …' if len(made) > 3 else '')
        if error:
            self.status.setText('%d brightened copies made, then: %s' % (len(made), error))
        else:
            self.status.setText('%d brightened cop%s saved: %s. The originals are unchanged.' % (
                len(made), 'y' if len(made) == 1 else 'ies', names))

    def closeEvent(self, ev):
        if self.scanner.running():
            if QMessageBox.question(self, 'Scan photos', 'A scan is running. Stop it and quit?') != \
                    QMessageBox.StandardButton.Yes:
                ev.ignore()
                return
        self.scanner.stop()
        self.save_cfg()
        ev.accept()


def selftest(path, outdir, dpi=None):
    """No window: split one scan with every option on and write a report,
    outdir/selftest.txt (checks a build: numpy, scipy, OpenCV and the face
    model all load). Exit code 0 when photos were found."""
    lines = ['Scan Photos %s selftest on %s' % (VERSION, sys.platform)]
    code = 1
    try:
        t0 = time.time()
        img = Image.open(path)
        dpi = dpi or int(round((img.info.get('dpi') or (300, 300))[0])) or 300
        img = img.convert('RGB')
        photos = photofind.find_photos(img, dpi)
        lines.append('found %d photos at %d dpi in %.1f s' % (len(photos), dpi, time.time() - t0))
        lines.append('face finder available: %s' % orient.available())
        os.makedirs(outdir, exist_ok=True)
        for n, p in enumerate(photos, 1):
            crop = brighten.brighten(photofind.crop_photo(img, p, dpi))
            deg = orient.upright_turn(crop) if orient.available() else 0
            if deg:
                crop = crop.rotate(deg, expand=True)
            out = os.path.join(outdir, 'photo-%04d.jpg' % n)
            crop.save(out, quality=95, subsampling=0, dpi=(dpi, dpi))
            lines.append('%s  %.0f x %.0f mm, tilt %.1f, turned %d' % (
                os.path.basename(out), p.w / dpi * 25.4, p.h / dpi * 25.4, p.angle, deg))
        lines.append('total %.1f s' % (time.time() - t0))
        code = 0 if photos else 1
    except Exception as e:                           # noqa: BLE001
        import traceback
        lines.append('FAILED: ' + ''.join(traceback.format_exception(e)))
    lines.append('OK' if code == 0 else 'NOT OK')
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, 'selftest.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    return code


def main():
    if len(sys.argv) >= 4 and sys.argv[1] == '--selftest':
        return selftest(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else None)
    app = QApplication(sys.argv)
    app.setApplicationName('scan-photos')
    app.setDesktopFileName('scan-photos')
    icon = os.path.join(RES, 'icons', 'scan-photos.png')
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    win = Window()
    win.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
