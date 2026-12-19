"""Where files live, from source or packaged."""
import os
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    # Inside an AppImage the executable sits in a read-only mount; APPIMAGE is the file the user runs.
    APP_DIR = Path(os.environ.get("APPIMAGE") or sys.executable).resolve().parent
    BUNDLE_DIR = Path(sys._MEIPASS)
else:
    APP_DIR = BUNDLE_DIR = Path(__file__).resolve().parent


def restore_library_path(env=os.environ):
    """Packaged Linux: PyInstaller points LD_LIBRARY_PATH at its own libraries, and the
    browser that openUrl starts would load them. This program has already read it."""
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        env.pop("LD_LIBRARY_PATH", None)
        if original is not None:
            env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"] = original


def find(base, name):
    """A file beside the app wins over the copy packed into it."""
    path = Path(base) / name
    return path if path.exists() else BUNDLE_DIR / name
