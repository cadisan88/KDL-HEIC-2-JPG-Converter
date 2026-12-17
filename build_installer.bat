@echo off
rem Builds an installer: dist\KDL-HEIC-2-JPG-Converter-Setup-1.1.0.exe
rem Needs Inno Setup 6 (free): https://jrsoftware.org/isdl.php
cd /d "%~dp0"
set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" (
  echo Inno Setup 6 was not found. Install it from https://jrsoftware.org/isdl.php and run this again.
  pause
  exit /b 1
)
python -m pip install -r requirements.txt pyinstaller || goto :error
rem a folder build (not --onefile) so the installed app opens instantly
python -m PyInstaller --noconfirm --clean --onedir --windowed ^
  --name "KDL HEIC-2-JPG Converter" ^
  --icon app.ico --add-data "app.ico;." ^
  --version-file version_info.txt ^
  --collect-all pillow_heif ^
  --distpath build\installer_app ^
  heic2jpg.py || goto :error
"%ISCC%" installer.iss || goto :error
echo.
echo Done: see the dist folder.
pause
exit /b 0
:error
echo.
echo Build failed - see the messages above.
pause
exit /b 1
