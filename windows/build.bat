@echo off
rem Builds Scan Photos for Windows in one step: double-click it.
rem The first time it downloads Python and the libraries into build\ (about
rem 200 MB); then tests the code on a made-up scan, makes
rem "dist\Scan Photos\Scan Photos.exe", tests that on the same scan and packs
rem ScanPhotos-1.0-Windows.zip next to this file.
rem On GitHub (CI set) it uses the Python in PYTHON_EXE and doesn't pause.
setlocal
cd /d "%~dp0"
set PYVER=3.13.17
set PY=%~dp0build\python\tools\python.exe
if defined PYTHON_EXE set PY=%PYTHON_EXE%
set ZIP=ScanPhotos-1.0-Windows.zip
if not exist build mkdir build

if not defined PYTHON_EXE if not exist "%PY%" (
  echo === Downloading Python %PYVER% ===
  curl -L --fail -o build\python.zip https://api.nuget.org/v3-flatcontainer/python/%PYVER%/python.%PYVER%.nupkg || goto fail
  if not exist build\python mkdir build\python
  tar -xf build\python.zip -C build\python || goto fail
)
echo === Python libraries ===
"%PY%" -m pip --version >nul 2>&1 || "%PY%" -m ensurepip || goto fail
"%PY%" -m pip install --disable-pip-version-check --no-warn-script-location -q -r requirements.txt || goto fail

echo === Testing the code on a made-up scan ===
"%PY%" make_sample.py build\sample-scan.jpg || goto fail
"%PY%" ..\photoscan.py --selftest build\sample-scan.jpg build\selftest-code || goto fail

echo === Building Scan Photos.exe ===
"%PY%" -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller scan-photos.spec || goto fail
copy /y README.txt "dist\Scan Photos\" >nul || goto fail
copy /y LICENSES.txt "dist\Scan Photos\" >nul || goto fail

echo === Testing Scan Photos.exe on the same scan ===
if exist build\selftest rmdir /s /q build\selftest
powershell -NoProfile -Command "$p = Start-Process -PassThru -FilePath 'dist\Scan Photos\Scan Photos.exe' -ArgumentList '--selftest','build\sample-scan.jpg','build\selftest'; $null = $p.Handle; if (-not $p.WaitForExit(900000)) { $p.Kill(); 'Scan Photos.exe did not finish in 15 minutes'; exit 1 }; exit $p.ExitCode"
if exist build\selftest\selftest.txt type build\selftest\selftest.txt
findstr /x "OK" build\selftest\selftest.txt >nul && goto packit
if exist build\selftest\selftest-trace.txt type build\selftest\selftest-trace.txt
goto fail

:packit

echo === Packing %ZIP% ===
if exist "%ZIP%" del "%ZIP%"
rem (Python's zip: PowerShell's Compress-Archive writes \ into the paths, which breaks the zip standard)
"%PY%" -c "import shutil; shutil.make_archive('%ZIP:~0,-4%', 'zip', 'dist', 'Scan Photos')" || goto fail
echo.
echo Done: %~dp0%ZIP%
echo The program itself: %~dp0dist\Scan Photos\Scan Photos.exe
if not defined CI pause
exit /b 0

:fail
echo.
echo *** The build stopped with an error (see above). ***
if not defined CI pause
exit /b 1
