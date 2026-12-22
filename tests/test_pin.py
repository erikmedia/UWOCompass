import os
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from PIL import Image

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

import map_tab  # noqa: E402
from core import Course  # noqa: E402
from land_tab import LandTab  # noqa: E402
from settings_tab import SettingsTab  # noqa: E402

app = QApplication.instance() or QApplication([])


class ClearPinTest(unittest.TestCase):
    def test_button_shows_only_with_a_pin_and_removes_it(self):
        view = map_tab.MapView(Course(10, 6))
        view.resize(800, 400)
        view.show()
        app.processEvents()
        self.assertFalse(view.clear_pin.isVisible())
        view.pin = ("Naples", 1, 2)
        self.assertTrue(view.clear_pin.isVisible())
        self.assertLess(view.clear_pin.geometry().right(), 800)
        view.clear_pin.click()
        self.assertIsNone(view.pin)
        self.assertFalse(view.clear_pin.isVisible())


class MapSwitchTest(unittest.TestCase):
    def test_switches_maps_keeping_the_view_and_remembers(self):
        with tempfile.TemporaryDirectory() as folder:
            tab = map_tab.MapTab(folder)
            self.addCleanup(tab.shutdown)
            tab.map.view.center_on(100, 100)
            offset, colour = tab.map.view.offset_x, tab.map.image.tobytes()
            self.assertIsNone(tab.select_map("dark"))
            self.assertNotEqual(tab.map.image.tobytes(), colour)
            self.assertEqual(tab.map.view.offset_x, offset)
            again = map_tab.MapTab(folder)
            self.addCleanup(again.shutdown)
            self.assertEqual(again.map.image.tobytes(), tab.map.image.tobytes())
            self.assertIsNone(again.select_map("colour"))
            self.assertEqual(again.map.image.tobytes(), colour)

    def test_old_dark_choice_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "UWOCompass.state").write_text('{"dark_map": true}')
            tab = map_tab.MapTab(folder)
            self.addCleanup(tab.shutdown)
            self.assertEqual(tab.current_map, "dark")

    def test_add_and_remove_your_own_map(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as downloads:
            good, square, junk = (Path(downloads, n) for n in ("New world.png", "square.png", "junk.png"))
            Image.new("RGB", (2048, 1024), (1, 2, 3)).save(good)
            Image.new("RGB", (500, 500)).save(square)
            junk.write_bytes(b"not a picture")
            tab = map_tab.MapTab(folder)
            self.addCleanup(tab.shutdown)
            settings = SettingsTab(tab, "9.9", "a/b")
            for bad in (square, junk):
                self.assertTrue(tab.add_map(bad), bad)
            self.assertFalse(tab.maps_dir.exists() and list(tab.maps_dir.iterdir()))
            self.assertIsNone(tab.add_map(good))
            good.unlink()  # the app keeps its own copy
            again = map_tab.MapTab(folder)
            self.addCleanup(again.shutdown)
            self.assertEqual((again.current_map, again.map.image.size), ("New world.png", (2048, 1024)))
            settings.refresh()
            self.assertEqual((settings.maps.currentText(), settings.remove_button.isEnabled()), ("New world", True))
            with mock.patch.object(QMessageBox, "exec", return_value=QMessageBox.No):
                settings.remove_button.click()
            self.assertEqual(tab.current_map, "New world.png")
            with mock.patch.object(QMessageBox, "exec", return_value=QMessageBox.Yes):
                settings.remove_button.click()
            self.assertEqual((tab.current_map, settings.maps.count()), ("colour", 2))
            self.assertFalse(settings.remove_button.isEnabled())
            self.assertFalse((tab.maps_dir / "New world.png").exists())
            self.assertTrue(tab.remove_map("dark"))

    def test_maps_folder_changed_by_hand(self):
        with tempfile.TemporaryDirectory() as folder:
            maps = Path(folder, "maps")
            maps.mkdir()
            Image.new("RGB", (500, 500)).save(maps / "square.png")
            Image.new("RGB", (200, 100)).save(maps / "gone.png")
            Path(folder, "UWOCompass.state").write_text('{"map": ["not a name"]}')
            tab = map_tab.MapTab(folder)
            self.addCleanup(tab.shutdown)
            self.assertEqual(tab.current_map, "colour")
            self.assertIn("twice as wide", tab.select_map("square.png"))
            self.assertIsNone(tab.select_map("gone.png"))
            (maps / "gone.png").unlink()
            self.assertIn("no longer", tab.select_map("gone.png"))
            self.assertIsNone(tab.remove_map("gone.png"))
            self.assertEqual(tab.current_map, "colour")


class NarrowWindowTest(unittest.TestCase):
    def test_route_and_landing_point_do_not_force_the_window_larger(self):
        with tempfile.TemporaryDirectory() as folder:
            tab = map_tab.MapTab(folder)
            self.addCleanup(tab.shutdown)
            tab.start_route("A long quest title", [{"place": "Seville", "step": 1, "text": "Search",
                                                    "at": None, "land": "x"}])
            self.assertLessEqual(tab.minimumSizeHint().width(), 400)
        land = LandTab(Path(__file__).resolve().parent.parent / "data" / "land.json", Path("nowhere"))
        land.resize(420, 470)
        land.show()
        self.addCleanup(land.close)
        for row in range(len(land.points)):
            land.table.selectRow(row)
            app.processEvents()
            self.assertLessEqual(land.minimumSizeHint().height(), 470, land.points[row]["name"])

class FollowTest(unittest.TestCase):
    def test_follow_pauses_for_drag_and_pin_and_settings_are_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            tab = map_tab.MapTab(folder)
            self.addCleanup(tab.shutdown)
            tab.resize(800, 500)
            tab.show()
            app.processEvents()
            view = tab.map

            def off_centre():
                x, y = view.view.to_view(*tab.course.pos)
                return abs(x - view.width() / 2) + abs(y - view.height() / 2)

            view.view.zoom_at(0, 0, True)
            view.view.zoom_at(0, 0, True)
            tab.on_fix(8000, 4000, 1.0, 1.0)
            settings = SettingsTab(tab, "9.9", "a/b")
            settings.follow.click()
            tab.on_fix(8600, 4200, 1.0, 2.0)
            self.assertLess(off_centre(), 4)
            QTest.mousePress(view, Qt.LeftButton, pos=QPoint(100, 100))
            QTest.mouseMove(view, QPoint(101, 100))
            self.assertFalse(view.paused)  # a click that shakes is not a drag
            QTest.mouseMove(view, QPoint(200, 100))
            QTest.mouseRelease(view, Qt.LeftButton, pos=QPoint(200, 100))
            self.assertTrue(view.paused)
            tab.recenter()
            view.set_image(Image.new("RGB", (6000, 3000)))  # another map, no new fix
            self.assertLess(off_centre(), 4)
            tab.set_pin("Lisbon", 100, 4000)
            tab.on_fix(8700, 4200, 1.0, 3.0)
            self.assertGreater(off_centre(), 50)
            tab.recenter()
            self.assertLess(off_centre(), 4)
            view.paused = True
            tab.toggle_follow()
            self.assertEqual((view.follow, view.paused), (True, False))
            settings.trail.click()
            again = map_tab.MapTab(folder)
            self.addCleanup(again.shutdown)
            self.assertEqual((again.map.follow, again.map.show_trail), (True, False))

class LineColourTest(unittest.TestCase):
    def test_colours_are_chosen_remembered_and_reset(self):
        with tempfile.TemporaryDirectory() as folder:
            tab = map_tab.MapTab(folder)
            self.addCleanup(tab.shutdown)
            settings = SettingsTab(tab, "9.9", "a/b")
            with mock.patch("settings_tab.QColorDialog.getColor", return_value=QColor("#00ff00")):
                settings.color_buttons["view"].click()
            with mock.patch("settings_tab.QColorDialog.getColor", return_value=QColor()):  # cancelled
                settings.color_buttons["heading"].click()
            again = map_tab.MapTab(folder)
            self.addCleanup(again.shutdown)
            self.assertEqual(again.map.line_colors, {"heading": "#ffff00", "view": "#00ff00"})
            again.reset_line_colors()
            self.assertEqual(again.map.line_colors, map_tab.LINE_COLORS)
            Path(folder, "UWOCompass.state").write_text('{"view_color": "nonsense"}')
            broken = map_tab.MapTab(folder)
            self.addCleanup(broken.shutdown)
            self.assertEqual(broken.map.line_colors, map_tab.LINE_COLORS)

class MarkerTest(unittest.TestCase):
    def test_markers_are_added_found_removed_and_remembered(self):
        with tempfile.TemporaryDirectory() as folder:
            tab = map_tab.MapTab(folder)
            self.addCleanup(tab.shutdown)
            tab.resize(800, 500)
            tab.show()
            app.processEvents()
            view = tab.map
            lon, lat = view.view.from_view(400, 250)
            view.add_marker(lon, lat)
            view.add_marker(lon, lat)  # the same spot twice is one marker
            view.add_marker(100, 200)
            self.assertEqual(view.markers, [(lon, lat), (100, 200)])
            x, y = view.view.to_view(lon, lat)
            self.assertEqual(view.marker_at(x, y - 15), 0)
            self.assertIsNone(view.marker_at(x + 100, y + 100))
            again = map_tab.MapTab(folder)
            self.addCleanup(again.shutdown)
            self.assertEqual(again.map.markers, [(lon, lat), (100, 200)])
            view.remove_marker(0)
            self.assertEqual(view.markers, [(100, 200)])
            view.clear_markers()
            self.assertEqual(map_tab.MapTab(folder).map.markers, [])
            Path(folder, "UWOCompass.state").write_text('{"markers": [[1, 2], [99999, 1], "x", [1.5, 2]]}')
            self.assertEqual(map_tab.MapTab(folder).map.markers, [(1, 2)])  # bad entries are dropped


if __name__ == "__main__":
    unittest.main()
