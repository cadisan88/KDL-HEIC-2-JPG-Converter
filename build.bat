@echo off
rem Builds dist\KDL HEIC-2-JPG Converter.exe  (double-click this file or run it from a terminal)
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller || goto :error
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "KDL HEIC-2-JPG Converter" ^
  --icon app.ico --add-data "app.ico;." --splash splash.png ^
  --version-file version_info.txt ^
  --collect-all pillow_heif ^
  heic2jpg.py || goto :error
echo.
echo Done: dist\KDL HEIC-2-JPG Converter.exe
pause
exit /b 0
:error
echo.
echo Build failed - see the messages above.
pause
exit /b 1
