import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

import map_tab  # noqa: E402
from core import Course  # noqa: E402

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
            tab.map_button.click()
            self.assertNotEqual(tab.map.image.tobytes(), colour)
            self.assertEqual((tab.map.view.offset_x, tab.map_button.text()), (offset, "Colour map"))
            again = map_tab.MapTab(folder)
            self.addCleanup(again.shutdown)
            self.assertEqual(again.map.image.tobytes(), tab.map.image.tobytes())
            again.map_button.click()
            self.assertEqual(again.map.image.tobytes(), colour)


if __name__ == "__main__":
    unittest.main()
