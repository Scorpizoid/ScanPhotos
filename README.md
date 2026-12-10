# Scan Photos

<img src="docs/icon.png" alt="Scan Photos icon: tilted photos on a scanner's glass" align="right">

Digitize a box of old photos quickly: lay several photos on a flatbed scanner, press **Scan**, and each one is found, straightened, cropped and saved as its own JPEG. For Windows and Linux.

<img src="docs/screenshot.png" alt="The Scan Photos window after a scan: three photos found and outlined" width="460">

## Features

- **Finds every photo on the glass:** tilted, small or large, and close together (1–3 mm apart is fine). Each one is cut along its real edges, with no white strip of the lid left over.
- **Straightens tilted photos** and cuts them out of the full-resolution scan in one pass.
- **Turn upright:** sideways and upside-down photos are turned by the faces in them. A photo without clear faces stays the way it lay.
- **Brighten:** for dark or faded prints. Each colour channel is stretched to the full range (which also takes out a colour cast and yellowed whites), then the midtones are lifted.
- **Keeps the full scan**, so it can be split again; **Split a file…** splits scans made with any other program.
- Photos are saved as `photo-0001.jpg`, `photo-0002.jpg`, … in *Pictures/Scanned photos*, and the numbering carries on next time.

## How it works

- **Finding the photos:** on a 100 dpi copy of the scan, the lid's colour is measured (a lid can scan neutral one day and yellowish the next) and its brightness is fitted as a smooth surface (the lamp is brighter in the middle). Anything that differs from it counts as photo: a colour cast, real darkening (deeper than the lid's own shading next to a photo), paper brighter than the lid, an outline, or the thin shadow a photo's edge casts. Photos that touch are split apart by eroding until they separate. The smallest rotated rectangle around each one gives its tilt and size.
- **Exact edges:** each side is then looked at in the full-resolution scan, from 2.5 mm outside to 6 mm inside. Lines that look like lid are walked through until the photo starts, and the sharpest brightness jump there is the edge. White that is about equally deep on all four sides is the photo's own white border, and it's kept.
- **Which way up:** each photo is tried in all four orientations, and OpenCV's [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) face detector looks for faces in each. It finds faces well only when they are about upright, so the orientation with the most sure faces (confidence 0.90 or more, eyes above the mouth) wins if it clearly beats the others. Tested on 57 real family photos: it turned the 3 that needed it, all correctly, and none of the 54 upright ones; for 13 it wasn't sure and left them as they were.

## Install

### Windows

Download `ScanPhotos-1.0-Windows.zip` from the [releases](../../releases), unzip it anywhere and run **Scan Photos.exe**. The program isn't signed, so the first time Windows may say "Windows protected your PC": click *More info*, then *Run anyway*.

Scanning goes through WIA, the scanner interface built into Windows. If your scanner works in Windows Scan or Windows Fax and Scan, it works here. Otherwise scan with the scanner's own software and use **Split a file…**. The Windows version is new: scanning on it hasn't been tried on many scanners yet.

### Linux

Scanning goes through SANE. On Debian or Ubuntu:

```bash
sudo apt install python3-pyqt6 python3-numpy python3-scipy python3-pil python3-opencv sane-utils
./install.sh
```

Then start **Scan Photos** from the app menu (Graphics). `install.sh` installs for your user only, no sudo; `uninstall.sh` removes it. Without `python3-opencv` everything works except Turn upright.

Tested with a Canon CanoScan 5600F (SANE's genesys backend) at 300, 600 and 1200 dpi.

## Tips

- Leave a few millimetres between the photos and from the edges of the glass: the strip under the glass frame isn't scanned at all.
- 300 dpi is enough for the screen; 600 dpi for prints and enlargements.
- Only one program can use a scanner at a time: close other scanning programs first.

## Command line

| Command | What |
|---|---|
| `photofind.py SCAN.jpg [DPI] --out DIR` | Finds, straightens and crops the photos of one scan |
| `brighten.py PHOTO.jpg … [--gamma 1.4]` | Writes a brightened copy of each, `NAME-bright.jpg` |
| `orient.py PHOTO.jpg … [--apply]` | Prints which way each photo should turn; `--apply` turns the files |
| `photoscan.py --selftest SCAN OUTDIR` | Splits one scan with every option on, without a window, and writes `selftest.txt` |

## What's in it

| Path | What |
|---|---|
| `photoscan.py` | The window |
| `photofind.py` | Finds, straightens and crops the photos |
| `orient.py` | Which way up a photo is, by the faces in it |
| `brighten.py` | Brightens dark or faded photos |
| `scanners.py` | Scanning: SANE's `scanimage` on Linux, WIA on Windows |
| `wia.py` | WIA scanning through pywin32 (`python wia.py` lists the scanners) |
| `models/` | The YuNet face detection model (232 KB) and its licence |
| `icons/` | The icon; `make_icon.py` draws it |
| `install.sh`, `uninstall.sh`, `scan-photos.desktop` | The Linux installation |
| `windows/` | The Windows build: `build.bat`, the PyInstaller recipe and its `start.py`, pinned libraries, the README and licences for the zip |
| `tests/test_synthetic.py` | Checks photo finding on made-up scans |
| `.github/workflows/build.yml` | Tests on Linux and builds the Windows zip on every push |

## Build the Windows version

On a Windows PC, double-click `windows\build.bat`. The first time it downloads Python 3.13 and the libraries (about 200 MB) into `windows\build`, tests the code on a made-up scan, builds `Scan Photos.exe` with PyInstaller, tests that on the same scan and packs `ScanPhotos-1.0-Windows.zip`.

GitHub Actions does the same on every push and keeps the zip as an artifact; pushing a tag like `v1.0` also attaches it to a release.

## Tests

```bash
python3 tests/test_synthetic.py
```

Five made-up photos (one with a white border, one passport-sized, tilted up to 7°, one against the glass edge) must come out within 1 mm of their size and 0.4° of straight; with uneven light, dust and a hair there must still be five; an empty lid must give none; and on a yellowish lid the five must still come out at their sizes.

## Licence

GPL v3 or later, see `LICENSE`. The YuNet face model is MIT licensed (© 2020 Shiqi Yu), see `models/LICENSE-YuNet.txt`. The Windows zip bundles Python, PyQt6, Qt, NumPy, SciPy, Pillow, OpenCV and pywin32 under their own licences, listed in `windows/LICENSES.txt`.

Written by Sami Vuori together with Claude (Anthropic).
