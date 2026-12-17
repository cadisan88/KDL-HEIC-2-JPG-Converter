# KDL HEIC-2-JPG Converter

A Windows desktop app that batch converts HEIC and HEIF photos (the format iPhones use) to JPG or PNG.

It is written in Python with [Pillow](https://python-pillow.org/), [pillow-heif](https://github.com/bigcat88/pillow_heif) and [PySide6](https://doc.qt.io/qtforpython-6/). The HEIC decoder comes with the app, so Windows does not need the HEIF or HEVC extensions from the Microsoft Store.

## Features

- Drag and drop photos or folders onto the window, or add them with the buttons. Adding a folder also searches its subfolders.
- Converts to **JPG**, with a quality slider from 40 to 100 (92 by default), or to **PNG** (lossless, larger files).
- Lets you choose what happens to metadata: keep everything (date, camera, location), keep everything except the GPS location, or remove all of it. The colour profile is always kept.
- Saves the new files next to the originals or in a folder you choose.
- Skips files that already exist, unless you turn on overwriting in Settings.
- Converts several photos at once and shows progress, time left and a status for each file. You can stop at any time.
- Can add **"Convert to JPG with KDL"** to the Explorer right-click menu for `.heic` and `.heif` files and for folders.
- Includes light and dark themes and keyboard shortcuts.

### Keyboard shortcuts

| Keys | Action |
|---|---|
| `Ctrl+O` | Add photos |
| `Ctrl+Shift+O` | Add a folder |
| `Delete` | Remove the selected photos from the list |
| `Ctrl+Enter` | Convert all |
| `Esc` | Stop |
| `Ctrl+,` | Settings |

## Install

Download `KDL HEIC-2-JPG Converter.exe` from the [Releases](../../releases) page and run it. It is a single file and needs nothing else installed.

Requires 64-bit Windows 10 or 11.

You can also build an installer yourself with `build_installer.bat` (see [Build](#build)). It installs for your user only, so it needs no administrator rights. It can add a desktop shortcut and the right-click menu entry, and the app opens faster than the single-file version.

## Run from source

Requires Python 3.9 or newer.

```powershell
pip install -r requirements.txt
python heic2jpg.py
```

You can also pass files or folders. Add `--convert` to start converting right away:

```powershell
python heic2jpg.py "C:\Photos\iPhone" --convert
```

### Command-line script

`heic2jpg_cli.py` is a small script without a window. It converts every `.heic` and `.heif` file in a folder and its subfolders to `.jpg` (quality 92, metadata kept), saves each one next to its original, and skips files that already exist.

```powershell
pip install pillow pillow-heif
python heic2jpg_cli.py "C:\Photos\iPhone"
```

## Build

| Script | Output | Needs |
|---|---|---|
| `build.bat` | `dist\KDL HEIC-2-JPG Converter.exe` (single file) | Python |
| `build_installer.bat` | `dist\KDL-HEIC-2-JPG-Converter-Setup-<version>.exe` | Python and [Inno Setup 6](https://jrsoftware.org/isdl.php) |

Both scripts install the requirements and PyInstaller first.

For a new release, update the version in `version_info.txt` (both tuples and both strings) and `AppVersion` in `installer.iss`.

## License

TODO: choose a license and add a `LICENSE` file.
