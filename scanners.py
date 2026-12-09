# SPDX-License-Identifier: GPL-3.0-or-later
"""Scanner access for Scan Photos: SANE's scanimage on Linux, WIA (Windows
Image Acquisition, built into Windows) on Windows.

    backend(parent) -> object with
        devices(list of (id, name), error)   signal: answer to list()
        progress(int)                        signal: 0..100, or -1 when unknown
        scanned(str)                         signal: '' when the scan is saved, else the error
        list(), scan(device_id, dpi, path), stop(), running()

The WIA part itself is in wia.py (no Qt, so it can be tried alone).
"""
import re
import sys
import threading

from PyQt6.QtCore import QObject, QProcess, pyqtSignal

BUSY_HINT_LINUX = 'Another program (Skanpage?) may be holding it: close it and restart this window.'
BUSY_HINT_WINDOWS = 'Another program (Windows Scan, Windows Fax and Scan?) may be using it: close it and try again.'


class _Base(QObject):
    devices = pyqtSignal(list, str)
    progress = pyqtSignal(int)
    scanned = pyqtSignal(str)
    busy_hint = ''


# ---------------------------------------------------------------- Linux: SANE
class Sane(_Base):
    busy_hint = BUSY_HINT_LINUX

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lister = None
        self.proc = None
        self.err = b''

    def list(self):
        self.lister = QProcess(self)
        self.lister.finished.connect(self._listed)
        self.lister.errorOccurred.connect(self._list_failed)
        self.lister.start('scanimage', ['-f', '%d\t%v %m%n'])

    def _list_failed(self, error):
        if error == QProcess.ProcessError.FailedToStart:     # not when stop() ends it
            self.devices.emit([], 'scanimage is missing: sudo apt install sane-utils')

    def _listed(self):
        out = bytes(self.lister.readAllStandardOutput()).decode(errors='replace')
        found = []
        for line in out.splitlines():
            if '\t' in line:
                dev, name = line.split('\t', 1)
                found.append((dev, name.strip() or dev))
        # network (eSCL/AirScan) duplicates of USB scanners last
        found.sort(key=lambda d: d[0].startswith(('airscan:', 'escl:')))
        self.devices.emit(found, '')

    def scan(self, device, dpi, path):
        self.err = b''
        self.proc = QProcess(self)
        self.proc.readyReadStandardError.connect(self._progress)
        self.proc.finished.connect(lambda code, _s: self._done(code, path))
        self.proc.start('scanimage', ['-d', device, '--mode', 'Color', '--resolution', str(dpi),
                                      '--format=tiff', '-p', '-o', path])

    def _progress(self):
        data = bytes(self.proc.readAllStandardError())
        self.err += data
        m = re.findall(rb'Progress: ([\d.]+)%', data)
        if m:
            self.progress.emit(int(float(m[-1])))

    def _done(self, code, path):
        import os
        if code == 0 and os.path.exists(path) and os.path.getsize(path) > 0:
            self.scanned.emit('')
            return
        msg = re.sub(rb'Progress: [\d.]+%\s*', b'', self.err).decode(errors='replace').strip()
        if 'busy' in msg.lower():
            msg = 'The scanner is in use by another program (Skanpage?). Close it and scan again.'
        self.scanned.emit(msg or 'scanimage exited with %d' % code)

    def running(self):
        return bool(self.proc and self.proc.state() != QProcess.ProcessState.NotRunning)

    def stop(self):
        for p in (self.lister, self.proc):
            if p and p.state() != QProcess.ProcessState.NotRunning:
                p.kill()
                p.waitForFinished(3000)


# ------------------------------------------------------------- Windows: WIA
class Wia(_Base):
    busy_hint = BUSY_HINT_WINDOWS

    def __init__(self, parent=None):
        super().__init__(parent)
        self.thread = None
        self.dpi_used = None

    def list(self):
        def run():
            try:
                import wia
                self.devices.emit(wia.devices(), '')
            except Exception as e:                    # noqa: BLE001
                import wia
                msg = wia.message(e) if type(e).__name__ == 'com_error' else str(e)
                self.devices.emit([], msg)
        threading.Thread(target=run, daemon=True).start()

    def scan(self, device, dpi, path):
        def run():
            import os
            import wia
            try:
                if os.path.exists(path):
                    os.remove(path)
                self.dpi_used = wia.scan(device, dpi, path)
                self.scanned.emit('')
            except Exception as e:                    # noqa: BLE001
                self.scanned.emit(wia.message(e) if type(e).__name__ == 'com_error' else str(e))
        self.progress.emit(-1)                        # WIA gives no progress
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def stop(self):
        pass                                          # a WIA transfer can't be stopped; it ends with the program


def backend(parent=None):
    return Wia(parent) if sys.platform == 'win32' else Sane(parent)
