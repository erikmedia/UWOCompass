"""Package for the current OS: dist/UWOCompass.exe, or dist/UWOCompass-x86_64.AppImage (needs APPIMAGETOOL)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import PyInstaller.__main__
from PIL import Image

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
linux = sys.platform.startswith("linux")

PyInstaller.__main__.run([str(ROOT / "build.spec"), "--noconfirm", "--clean", "--distpath", str(DIST)])

if linux:
    appdir = ROOT / "build" / "UWOCompass.AppDir"
    shutil.rmtree(appdir, ignore_errors=True)
    shutil.copytree(DIST / "UWOCompass", appdir / "usr" / "bin", symlinks=True)
    os.symlink("usr/bin/UWOCompass", appdir / "AppRun")
    Image.open(ROOT / "icon.ico").save(appdir / "uwocompass.png")
    (appdir / "uwocompass.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=UWOCompass\nExec=UWOCompass\n"
        "Icon=uwocompass\nCategories=Game;\nTerminal=false\n")
    subprocess.run([os.environ["APPIMAGETOOL"], str(appdir), str(DIST / "UWOCompass-x86_64.AppImage")],
                   check=True, env={**os.environ, "ARCH": "x86_64"})
