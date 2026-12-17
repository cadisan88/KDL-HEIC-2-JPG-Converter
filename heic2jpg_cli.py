"""Convert every .heic/.heif image in a folder and its subfolders to .jpg.

Usage:  python heic2jpg.py "C:\\path\\to\\folder"
Requires: pip install pillow pillow-heif
"""
import sys
from pathlib import Path

from PIL import Image
from pillow_heif import register_heif_opener

register_heif_opener()  # lets Pillow open HEIC/HEIF files


def main() -> None:
    if len(sys.argv) != 2:
        print('Usage: python heic2jpg.py "C:\\path\\to\\folder"')
        sys.exit(1)

    root = Path(sys.argv[1])
    if not root.is_dir():
        print(f"Not a folder: {root}")
        sys.exit(1)

    converted = skipped = failed = 0
    # rglob walks all subfolders; the suffix check is case-insensitive (.HEIC, .heic, ...)
    for src in root.rglob("*"):
        if not src.is_file() or src.suffix.lower() not in (".heic", ".heif"):
            continue
        dst = src.with_suffix(".jpg")
        if dst.exists():
            print(f"skip (exists)  {dst}")
            skipped += 1
            continue
        try:
            with Image.open(src) as img:
                exif = img.info.get("exif") or b""
                img.convert("RGB").save(dst, "JPEG", quality=92, exif=exif)
            print(f"ok             {src} -> {dst.name}")
            converted += 1
        except Exception as e:
            print(f"FAILED         {src}: {e}")
            failed += 1

    print(f"\nDone: {converted} converted, {skipped} skipped, {failed} failed.")


if __name__ == "__main__":
    main()
