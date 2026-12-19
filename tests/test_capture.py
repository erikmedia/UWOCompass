import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import capture  # noqa: E402

GEOMETRY = "WINDOW=41943041\nX=100\nY=50\nWIDTH=1600\nHEIGHT=1024\nSCREEN=0\n"


def fake_xdotool(outputs):
    def run(args, **kwargs):
        out = outputs.get(args[1])
        return subprocess.CompletedProcess(args, 1 if out is None else 0, out or "", "")
    return run


class ParsingTest(unittest.TestCase):
    def test_geometry(self):
        self.assertEqual(capture.parse_geometry(GEOMETRY), (100, 50, 1600, 1024))
        self.assertIsNone(capture.parse_geometry(""))
        self.assertIsNone(capture.parse_geometry("X=1\nY=a\nWIDTH=2\nHEIGHT=3"))

    def test_window_ids(self):
        self.assertEqual(capture.parse_window_ids("123\n456\n"), [123, 456])
        self.assertEqual(capture.parse_window_ids(""), [])


@mock.patch.dict(os.environ, {"DISPLAY": ":0"})
@mock.patch("capture.shutil.which", return_value="/usr/bin/xdotool")
class X11Test(unittest.TestCase):
    OUTPUTS = {"search": "41943041\n41943099\n", "getactivewindow": "41943099\n",
               "getwindowname": "Uncharted Waters Online\n", "getwindowgeometry": GEOMETRY}

    def window(self, outputs=None):
        patcher = mock.patch("capture.subprocess.run",
                             side_effect=fake_xdotool(outputs or self.OUTPUTS))
        patcher.start()
        self.addCleanup(patcher.stop)
        return capture.GameWindow(capture.X11Backend())

    def test_find_lock_and_region(self, _):
        game = self.window()
        self.assertIsNone(game.backend.problem())
        self.assertEqual(game.find_all(), [41943041, 41943099])
        self.assertEqual(game.get_window(), 41943099)  # follows the foreground
        game.lock_to(41943041)
        self.assertEqual(game.get_window(), 41943041)
        self.assertEqual(game.capture_region(41943041), (1528, 751, 60, 11))

    def test_lock_dropped_when_window_gone(self, _):
        game = self.window({"getactivewindow": "7\n", "getwindowname": "Terminal\n"})
        game.lock_to(41943041)
        self.assertIsNone(game.get_window())
        self.assertIsNone(game.locked)
        self.assertEqual(game.find_all(), [])

    def test_grab_uses_screen_coordinates(self, _):
        game = self.window()
        with mock.patch("capture.ImageGrab.grab",
                        return_value=Image.new("RGB", (60, 11), "white")) as grab:
            game.backend.grab(1, 1528, 751, 60, 11)
        grab.assert_called_once_with(bbox=(1628, 801, 1688, 812), xdisplay=":0")

    def test_black_grab_is_reported(self, _):
        game = self.window()
        with mock.patch("capture.ImageGrab.grab", return_value=Image.new("RGB", (60, 11))):
            with self.assertRaises(capture.CaptureError):
                game.backend.grab(1, 0, 0, 60, 11)

    def test_timeout_is_a_capture_error(self, _):
        with mock.patch("capture.subprocess.run",
                        side_effect=subprocess.TimeoutExpired("xdotool", 2)):
            with self.assertRaises(capture.CaptureError):
                capture.X11Backend().find_windows()


class ProblemTest(unittest.TestCase):
    def test_no_display(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIn("No X display", capture.X11Backend().problem())

    def test_no_xdotool(self):
        with mock.patch.dict(os.environ, {"DISPLAY": ":0"}), \
                mock.patch("capture.shutil.which", return_value=None):
            self.assertIn("xdotool is not installed", capture.X11Backend().problem())


class FrozenEnvTest(unittest.TestCase):
    def test_xdotool_gets_the_system_libraries(self):
        env = {"LD_LIBRARY_PATH": "/bundle", "LD_LIBRARY_PATH_ORIG": "/usr/lib"}
        done = subprocess.CompletedProcess((), 0, "", "")
        with mock.patch.dict("os.environ", env), mock.patch("capture.sys.frozen", True, create=True), \
                mock.patch("capture.subprocess.run", return_value=done) as run:
            capture.X11Backend._run(None, "search")
        self.assertEqual(run.call_args.kwargs["env"]["LD_LIBRARY_PATH"], "/usr/lib")


class PollTest(unittest.TestCase):
    def test_compass_failure_clears_the_view_and_still_reads_coordinates(self):
        import map_tab
        grabs = [Image.new("RGB", (60, 11)), capture.CaptureError("compass")]
        tab = mock.Mock(debug_capture=False)
        tab.game.get_window.return_value = 1
        tab.game.compass_region.return_value = (0, 0, 117, 105)
        tab.game.capture_region.return_value = (0, 0, 60, 11)
        tab.game.backend.grab.side_effect = grabs
        tab.ocr.read_coordinates.return_value = (100, 2046)
        map_tab.MapTab.poll_once(tab)
        tab._facing.emit.assert_called_once_with(None)
        tab._fix.emit.assert_called_once()
        self.assertEqual(4, len(tab._fix.emit.call_args[0]))  # lon, lat, speed, time read

    def test_distance_goes_by_when_read_not_when_shown(self):
        import core
        import map_tab
        tab = mock.Mock(auto_center=False)
        tab.odometer = core.Odometer()
        for when, lon in ((0.0, 100), (1.0, 102), (2.0, 104)):  # queued behind a busy GUI, shown at once
            map_tab.MapTab.on_fix(tab, lon, 2046, 2.0, when)
        self.assertEqual(4.0, tab.odometer.total)

    def test_no_view_without_sea_coordinates(self):
        import map_tab
        tab = mock.Mock(debug_capture=False)
        tab.game.get_window.return_value = 1
        tab.game.capture_region.return_value = (0, 0, 60, 11)
        tab.ocr.read_coordinates.return_value = None  # on land or in port
        map_tab.MapTab.poll_once(tab)
        tab._facing.emit.assert_called_once_with(None)
        tab.game.compass_region.assert_not_called()


if __name__ == "__main__":
    unittest.main()
