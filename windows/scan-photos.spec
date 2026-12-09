# PyInstaller recipe for Scan Photos on Windows; build.bat runs it.
# Everything but the .exe ends up in its _internal folder.
import os

src = os.path.abspath(os.path.join(SPECPATH, '..'))

a = Analysis(
    [os.path.join(SPECPATH, 'start.py')],          # starts photoscan; see start.py
    pathex=[src],
    datas=[(os.path.join(src, 'models', 'face_detection_yunet_2023mar.onnx'), 'models'),
           (os.path.join(src, 'models', 'LICENSE-YuNet.txt'), 'models'),
           (os.path.join(src, 'icons', 'scan-photos.png'), 'icons')],
    hiddenimports=['photoscan', 'wia', 'win32com.client', 'pythoncom', 'pywintypes'],
    excludes=['tkinter', 'matplotlib', 'IPython'],
)
# never used: OpenCV's video library (ffmpeg, about 30 MB) and Qt's software
# OpenGL (20 MB; plain widgets draw without OpenGL)
UNUSED = ('opencv_videoio_ffmpeg', 'opengl32sw.dll')
a.binaries = [b for b in a.binaries if not any(u in b[0].lower() for u in UNUSED)]

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Scan Photos',
          console=False, icon=os.path.join(src, 'icons', 'scan-photos.ico'))
coll = COLLECT(exe, a.binaries, a.datas, name='Scan Photos')
