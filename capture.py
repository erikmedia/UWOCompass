"""Find the game window, pick among several instances, grab the coordinate strip.

Windows: pywin32 + GDI. Linux: xdotool for windows, Pillow ImageGrab for pixels (X11/XWayland).
Window handles are ints on both.
"""
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageGrab

from core import capture_region, compass_region

GAME_WINDOW_TITLE = "Uncharted Waters Online"


class CaptureError(Exception):
    """A message meant for the user."""


class Backend:
    """problem() is None when usable; the rest is only called in that case."""

    def __init__(self, problem=None):
        self._problem = problem

    def problem(self):
        return self._problem


class WindowsBackend(Backend):
    def __init__(self):
        super().__init__()
        try:
            import win32con
            import win32gui
            import win32ui
        except ImportError:
            self._problem = "pywin32 is not installed. Run: pip install pywin32"
            return
        self.con, self.gui, self.ui = win32con, win32gui, win32ui

    def find_windows(self):
        results = []

        def callback(hwnd, _):
            try:
                if (GAME_WINDOW_TITLE.lower() in self.gui.GetWindowText(hwnd).lower()
                        and self.gui.IsWindowVisible(hwnd)):
                    results.append(hwnd)
            except Exception:
                pass

        self.gui.EnumWindows(callback, None)
        return results

    def exists(self, hwnd):
        try:
            return bool(self.gui.IsWindow(hwnd))
        except Exception:
            return False

    def active_window(self):
        try:
            return self.gui.GetForegroundWindow()
        except Exception:
            return None

    def title(self, hwnd):
        try:
            return self.gui.GetWindowText(hwnd)
        except Exception:
            return ""

    def client_size(self, hwnd):
        try:
            left, top, right, bottom = self.gui.GetClientRect(hwnd)
        except Exception:
            return None
        return right - left, bottom - top

    def grab(self, hwnd, x, y, w, h):
        """GDI BitBlt from the window DC (works with DirectX)."""
        gui = self.gui
        hwnd_dc = gui.GetDC(hwnd)
        mfc_dc = self.ui.CreateDCFromHandle(hwnd_dc)
        save_dc = mfc_dc.CreateCompatibleDC()
        bmp = self.ui.CreateBitmap()
        try:
            bmp.CreateCompatibleBitmap(mfc_dc, w, h)
            save_dc.SelectObject(bmp)
            save_dc.BitBlt((0, 0), (w, h), mfc_dc, (x, y), self.con.SRCCOPY)
            info = bmp.GetInfo()
            return Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]),
                                    bmp.GetBitmapBits(True), "raw", "BGRX", 0, 1)
        finally:
            gui.DeleteObject(bmp.GetHandle())
            save_dc.DeleteDC()
            mfc_dc.DeleteDC()
            gui.ReleaseDC(hwnd, hwnd_dc)


def parse_geometry(text):
    """`xdotool getwindowgeometry --shell` output -> (x, y, width, height), or None."""
    values = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    try:
        return tuple(int(values[k]) for k in ("X", "Y", "WIDTH", "HEIGHT"))
    except (KeyError, ValueError):
        return None


def parse_window_ids(text):
    return [int(line) for line in text.split() if line.isdigit()]


class X11Backend(Backend):
    def __init__(self):
        problem = None
        if not os.environ.get("DISPLAY"):
            problem = ("No X display (DISPLAY is not set). UWOCompass needs X11 or XWayland "
                       "to read the game window.")
        elif not shutil.which("xdotool"):
            problem = ("xdotool is not installed. Install it (e.g. sudo apt install xdotool) "
                       "and restart UWOCompass.")
        super().__init__(problem)

    def _run(self, *args):
        """stdout of an xdotool command, or "" if it failed (e.g. nothing found)."""
        env = dict(os.environ)
        if getattr(sys, "frozen", False):  # PyInstaller points this at its own libraries
            env["LD_LIBRARY_PATH"] = env.get("LD_LIBRARY_PATH_ORIG", "")
        try:
            done = subprocess.run(("xdotool",) + args, capture_output=True, text=True,
                                  errors="replace", timeout=2, env=env)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise CaptureError("xdotool failed: {}".format(e))
        return done.stdout if done.returncode == 0 else ""

    def _geometry(self, win):
        return parse_geometry(self._run("getwindowgeometry", "--shell", str(win)))

    def find_windows(self):
        # --name is a case-insensitive regex
        return parse_window_ids(
            self._run("search", "--onlyvisible", "--name", GAME_WINDOW_TITLE))

    def exists(self, win):
        return self._geometry(win) is not None

    def active_window(self):
        ids = parse_window_ids(self._run("getactivewindow"))
        return ids[0] if ids else None

    def title(self, win):
        return self._run("getwindowname", str(win)).rstrip("\n")

    def client_size(self, win):
        geo = self._geometry(win)
        return geo[2:] if geo else None

    def grab(self, win, x, y, w, h):
        """Grabs the screen, so the strip must not be covered by another window."""
        geo = self._geometry(win)
        if geo is None:
            raise CaptureError("The game window disappeared")
        left, top = geo[0] + x, geo[1] + y
        try:
            # Naming the display keeps Pillow on raw X11 pixels (no HiDPI scaling) and
            # stops it falling back to desktop screenshot tools.
            img = ImageGrab.grab(bbox=(left, top, left + w, top + h),
                                 xdisplay=os.environ["DISPLAY"])
        except OSError as e:
            raise CaptureError("Screen grab failed: {}".format(e))
        if img.getbbox() is None:
            raise CaptureError(
                "The screen grab is completely black. Under Wayland the compositor may block "
                "it: try an X11 (Xorg) session.")
        return img


def make_backend():
    if sys.platform == "win32":
        return WindowsBackend()
    if sys.platform.startswith("linux"):
        return X11Backend()
    return Backend("Live capture only works on Windows and Linux (X11). "
                   "The map still works without it.")


class GameWindow:
    """Follows the foreground game window, or one locked instance."""

    def __init__(self, backend=None):
        self.backend = backend or make_backend()
        self.locked = None

    def find_all(self):
        return self.backend.find_windows()

    def lock_to(self, win):
        self.locked = win

    def unlock(self):
        self.locked = None

    def get_window(self):
        """The window to read from, or None."""
        locked = self.locked
        if locked is not None:
            if self.backend.exists(locked):
                return locked
            self.locked = None  # gone, fall through
        win = self.backend.active_window()
        if win is not None and GAME_WINDOW_TITLE.lower() in self.backend.title(win).lower():
            return win
        return None

    def capture_region(self, win):
        size = self.backend.client_size(win)
        return capture_region(*size) if size else None

    def compass_region(self, win):
        size = self.backend.client_size(win)
        return compass_region(*size) if size else None
