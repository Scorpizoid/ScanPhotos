# SPDX-License-Identifier: GPL-3.0-or-later
"""WIA (Windows Image Acquisition, built into Windows) scanning for Scan
Photos, through pywin32's COM. No Qt here, so it can be tried alone:

    python wia.py                 lists the WIA scanners
    python wia.py 300 scan.bmp    scans the whole glass with the first one
"""
import sys

WIA_SCANNER = 1                                       # DeviceInfo.Type
WIA_FORMAT_BMP = '{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}'
P_INTENT, P_XRES, P_YRES = 6146, 6147, 6148           # item properties
P_XPOS, P_YPOS, P_XEXT, P_YEXT = 6149, 6150, 6151, 6152
P_DEPTH = 4104
P_BED_W, P_BED_H = 3074, 3075                         # device: bed size, 1/1000 inch
INTENT_COLOR = 1
WIA_ERRORS = {                                        # WIA HRESULT -> what to tell the user
    0x80210005: 'The scanner is off or not connected.',
    0x80210006: 'The scanner is busy: another program may be using it. Close it and try again.',
    0x80210007: 'The scanner is warming up. Wait a moment and try again.',
    0x80210008: 'The scanner needs attention (see its own software).',
    0x8021000A: 'Windows can\'t talk to the scanner. Check the cable, or unplug it and plug it in again.',
    0x8021000D: 'The scanner is locked: slide its transport lock switch to unlock it.',
    0x80210015: 'No scanner is connected.',
    0x80210016: 'The scanner\'s lid is open.',
    0x80210017: 'The scanner\'s lamp is off.',
    0x800401F3: 'Windows\' scanner support (WIA) isn\'t available on this PC.',   # CO_E_CLASSSTRING
}


def message(e):
    hr = e.args[0] if getattr(e, 'args', None) else None
    if hr == -2147352567 and len(e.args) > 2 and e.args[2]:   # DISP_E_EXCEPTION: the real code is inside
        hr = e.args[2][5]
    if not isinstance(hr, int):
        return str(e)
    hr &= 0xFFFFFFFF                                  # pywin32 gives it signed
    return WIA_ERRORS.get(hr, 'WIA error 0x%08X: %s' % (hr, e))


def _prop(props, pid):
    for p in props:
        if p.PropertyID == pid:
            return p
    return None


def _set(props, pid, value):
    p = _prop(props, pid)
    if p is None:
        return False
    try:
        p.Value = value
        return True
    except Exception:                                 # noqa: BLE001  (value the driver won't take)
        return False


def devices():
    """[(DeviceID, name)] of the WIA scanners."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        dm = win32com.client.Dispatch('WIA.DeviceManager')
        out = []
        for info in dm.DeviceInfos:
            if info.Type == WIA_SCANNER:
                out.append((info.DeviceID, info.Properties.Item('Name').Value))
        return out
    finally:
        pythoncom.CoUninitialize()


def scan(device_id, dpi, path):
    """Scan the whole glass in colour at dpi and save it to path (BMP)."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        dm = win32com.client.Dispatch('WIA.DeviceManager')
        info = next((i for i in dm.DeviceInfos if i.DeviceID == device_id), None)
        if info is None:
            raise RuntimeError('The scanner is no longer there. Is it on and plugged in?')
        dev = info.Connect()
        item = dev.Items.Item(1)
        props = item.Properties
        _set(props, P_INTENT, INTENT_COLOR)           # first: it can reset the others
        if not (_set(props, P_XRES, dpi) and _set(props, P_YRES, dpi)):
            p = _prop(props, P_XRES)                  # not offered: the nearest that is
            try:
                values = list(p.SubTypeValues)
            except Exception:                         # noqa: BLE001
                values = []
            if values:
                near = min(values, key=lambda v: abs(v - dpi))
                _set(props, P_XRES, near)
                _set(props, P_YRES, near)
        _set(props, P_DEPTH, 24)
        _set(props, P_XPOS, 0)
        _set(props, P_YPOS, 0)
        res = _prop(props, P_XRES).Value
        for ext, bed in ((P_XEXT, P_BED_W), (P_YEXT, P_BED_H)):
            p = _prop(props, ext)
            if p is None:
                continue
            try:
                most = p.SubTypeMax                   # the whole glass at this resolution
            except Exception:                         # noqa: BLE001
                b = _prop(dev.Properties, bed)
                most = int(b.Value * res / 1000) if b is not None else None
            if most:
                _set(props, ext, most)
        img = item.Transfer(WIA_FORMAT_BMP)
        img.SaveFile(path)
        return res
    finally:
        pythoncom.CoUninitialize()


if __name__ == '__main__':
    devs = devices()
    print('WIA scanners:', devs)
    if devs and len(sys.argv) > 2:
        print('scanned at', scan(devs[0][0], int(sys.argv[1]), sys.argv[2]), 'dpi')
