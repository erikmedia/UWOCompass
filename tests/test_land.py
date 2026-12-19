import json
import os
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

import build_land  # noqa: E402
import land_tab  # noqa: E402
import paths  # noqa: E402

TABLES = {"East_Africa_-_India": [
    ["Area Name", "Landing Point", "Location", "", "", "", "", ""],
    ["Sea", "South Britain Landing|British Isles South Coast", "16208,2483", "Ruins|Lone Cedar 3",
     "Logs, Rocks,<Red flowers,|\xa0Bark", "Mushrooms|?", "Ring (R14, 1 sniper)", "Bandits Lv4"],
    ["Sea", "Salisbury Plains", "British Isles South Coast|Stonehenge", "-", "-", "-", "", "-"],
    ["Sea", "Africa North Coast|Africa North Coast|East of Ceuta", "16098,3394", "-", "-", "-", "", "-"],
    [""] * 8,
]}


class ParseTest(unittest.TestCase):
    def test_parse(self):
        first, inland, noted = build_land.parse(TABLES)[:3]
        self.assertEqual(noted["page"], "Africa North Coast")
        self.assertEqual((first["region"], first["name"], first["page"], first["at"]),
                         ("East Africa / India", "South Britain Landing", "British Isles South Coast", (16208, 2483)))
        self.assertEqual(first["collection"], ["Logs", "Rocks", "Red flowers", "Bark"])
        self.assertEqual(first["search"], ["Ring (R14, 1 sniper)"])
        self.assertEqual(first["procurement"], ["Mushrooms"])
        self.assertIsNone(inland["at"])
        self.assertEqual(inland["landmarks"], [])
        self.assertIsNone(build_land.coords("(99999,1)"))


class LandTabTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_search_pin_and_picture(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "land.json").write_text(json.dumps(build_land.parse(TABLES)), encoding="utf-8")
            (folder / "british_isles_south_coast.PNG").write_bytes((ROOT / "tests" / "compass" / "north.png").read_bytes())
            tab = land_tab.LandTab(folder / "land.json", folder)
            pins = []
            tab.pinRequested.connect(lambda *a: pins.append(a))
            tab.table.selectRow(0)
            self.assertFalse(tab.picture.source.isNull())
            tab.pin()
            self.assertEqual(pins, [("South Britain Landing", 16208.0, 2483.0)])
            tab.table.selectRow(1)
            self.assertFalse(tab.pin_button.isEnabled())
            self.assertIn("Salisbury Plains.png", tab.picture.text())
            tab.search.setText("sniper")
            self.assertEqual(tab.count.text(), "1 of 3")
            self.assertIsNone(tab.current)

    def test_missing_or_bad_data(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "land.json"
            land_tab.LandTab(bad, folder)
            bad.write_text('[{"name": 1}]', encoding="utf-8")
            land_tab.LandTab(bad, folder)
            point = build_land.parse(TABLES)[0]
            bad.write_text(json.dumps([dict(point, at=[1])]), encoding="utf-8")
            self.assertFalse(hasattr(land_tab.LandTab(bad, folder), "table"))


class LibraryPathTest(unittest.TestCase):
    def test_frozen_linux_gives_the_browser_the_system_libraries(self):
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "platform", "linux"):
            for before, after in (({"LD_LIBRARY_PATH": "/bundle", "LD_LIBRARY_PATH_ORIG": "/mine"}, "/mine"),
                                  ({"LD_LIBRARY_PATH": "/bundle"}, None)):
                paths.restore_library_path(before)
                self.assertEqual(before.get("LD_LIBRARY_PATH"), after)


if __name__ == "__main__":
    unittest.main()
