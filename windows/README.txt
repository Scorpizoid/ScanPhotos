Scan Photos 1.0 for Windows
===========================

Lay several old photos on your flatbed scanner, press Scan, and each photo
is found, straightened, cropped and saved as its own JPEG file.

Start it
--------
Unzip the folder anywhere (for example to Documents) and double-click
"Scan Photos.exe". Keep the folder's other files next to it. To find it
again easily, right-click the .exe and choose "Pin to Start".

The first time, Windows may say "Windows protected your PC" because the
program isn't signed: click "More info", then "Run anyway".

Scanning
--------
- Lay the photos on the glass with a little space between them and from
  the edges of the glass, close the lid, choose a resolution and press Scan.
  300 dpi is enough for the screen, 600 dpi for prints and enlargements.
- The window shows the scan with each photo it found outlined and numbered.
- Photos are saved in Pictures\Scanned photos as photo-0001.jpg,
  photo-0002.jpg, ... The numbering carries on next time.
- Keep full scans: the whole scan is also saved (in "full scans"), so it can
  be split again later with "Split a file...".
- Brighten: dark or faded photos are saved brightened.
- Turn upright: sideways and upside-down photos are turned by the faces in
  them. Photos without clear faces stay the way they lay on the glass.
- Split a file...: splits a scan made with any other scanning program.
- Brighten files...: makes brightened copies of photos already saved.

The scanner
-----------
Scan Photos uses WIA, the scanner interface built into Windows, so the
scanner needs its WIA driver, which comes with the manufacturer's driver
package. If the scanner works in Windows Scan or Windows Fax and Scan, it
works here. If it isn't found, or another program is using it, you can
still scan with the scanner's own software and use "Split a file...".

Settings are kept in %APPDATA%\Scan Photos.

Licences: see LICENSES.txt.
