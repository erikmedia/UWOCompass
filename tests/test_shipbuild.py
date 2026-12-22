import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtWidgets import QApplication

import ship_calc
from builder_tab import BuilderTab

app = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parent.parent

SHIP = {"name": "Caravel", "class": "80", "base": [130, 180, 25, 0, 11, 5, 6, 28, 10, 162]}
LIMITS = [130, 50, 50, 9, 10, 9, 9, 16, 16, 17]
HULL = {"stats": {"0": [10, 30]}}
SAIL = {"stats": {"1": [10, 20], "2": [-10, 0]}}
GUN = {"stats": {"8": [2, 6]}}


def stats(**kwargs):
    rows = ship_calc.calculate(SHIP, LIMITS, {0: HULL, 1: SAIL, 2: GUN}, **kwargs)
    return {r[0]: r[5:] for r in rows}  # expected, low, high


class CalculateTest(unittest.TestCase):
    def test_parts_add_their_middle_value(self):
        got = stats()
        self.assertEqual(got[0], (150, 140, 160))
        self.assertEqual(got[1], (195, 190, 200))
        self.assertEqual(got[2], (20, 15, 25))
        self.assertEqual(got[8], (14, 12, 16))

    def test_limit_proficiency_material_and_load(self):
        self.assertEqual(stats(proficiency=20)[0], (150, 140, 160))  # cap 32 of 130
        self.assertEqual(stats(proficiency=20)[1], (192, 190, 192))  # cap 12 of 50
        self.assertEqual(stats(proficiency=0)[0], (130, 130, 130))
        iron = {"vsail": 90, "hsail": 90, "durability": 120}
        self.assertEqual(stats(material=iron)[0][0], 156 + 20)
        self.assertEqual(stats(material=iron)[1][0], 162 + 15)
        self.assertEqual(stats(excess=2)[1], (185, 180, 190))

    def test_what_is_missing(self):
        self.assertTrue(ship_calc.missing({0: HULL, 1: SAIL}, True))
        self.assertFalse(ship_calc.missing({0: HULL, 1: SAIL, 2: GUN}, True))
        self.assertTrue(ship_calc.missing({1: SAIL}, False))
        self.assertFalse(ship_calc.missing({1: SAIL, 3: GUN}, False))

    def test_rank_boost_caps(self):
        every = [b[0] for b in ship_calc.BOOSTS]
        self.assertEqual(ship_calc.boosted_rank(5, every), (14, 9))  # equipment 4 + five others
        equipment = [b[0] for b in ship_calc.BOOSTS if b[2]]
        self.assertEqual(ship_calc.boosted_rank(5, equipment), (9, 4))  # capped
        self.assertEqual(ship_calc.boosted_rank(5, ["Sea Monster's Ring"]), (7, 2))
        self.assertEqual(ship_calc.proficiency_gain(20, 17), 178)  # 20 x 17 x 0.525 = 178.5
        self.assertEqual(ship_calc.proficiency_gain(20, 17, 50), 267)
        self.assertEqual(ship_calc.boosted_rank(18, every), (20, 2))


class BuilderTabTest(unittest.TestCase):
    def test_choosing_ship_and_parts(self):
        tab = BuilderTab(ROOT / "data" / "shipbuild.json")
        tab.ship.setCurrentIndex(tab.ship.findText("Caravel"))
        for box, name in zip(tab.slots, ("Small Flush Deck Style Hull", "Small Latin Sail", "Modified Light Gun Port")):
            box.setCurrentIndex(box.findData(name))
            self.assertEqual(box.currentData(), name)
        self.assertEqual(tab.warning.text(), "")
        self.assertEqual(tab.table.item(0, 4).text(), "150")
        tab.mode.setCurrentIndex(1)  # upgrade: no hull
        self.assertNotIn(0, tab.chosen())
        self.assertEqual(tab.table.item(0, 4).text(), "130")
        tab.boosts["Shipwright's saw"].setChecked(True)
        self.assertIn("Boosted rank: 2 (+1)", tab.rank_label.text())

    def test_unknown_ship_text_is_not_kept(self):
        tab = BuilderTab(ROOT / "data" / "shipbuild.json")
        for typed, shown in (("zzz", "Caravel"), ("", "Caravel"), ("caravel", "Caravel")):
            tab.ship.setCurrentIndex(tab.ship.findText("Caravel"))
            tab.ship.setEditText(typed)
            tab.ship.lineEdit().editingFinished.emit()
            self.assertEqual(tab.ship.currentText(), shown)

    def test_partial_data(self):
        good = json.loads((ROOT / "data" / "shipbuild.json").read_text(encoding="utf-8"))
        ship = dict(good["ships"][0], **{"class": "999"})
        for bad in ({"ships": []}, {"ships": good["ships"] + [ship]}, {"parts": [{"name": "x", "slot": "arm"}]},
                    {"materials": [{"name": "x"}]}):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "shipbuild.json"
                path.write_text(json.dumps(dict(good, **bad)), encoding="utf-8")
                self.assertFalse(hasattr(BuilderTab(path), "table"), list(bad))

    def test_missing_data(self):
        with tempfile.TemporaryDirectory() as folder:
            tab = BuilderTab(Path(folder) / "shipbuild.json")
            self.assertFalse(hasattr(tab, "table"))


if __name__ == "__main__":
    unittest.main()
