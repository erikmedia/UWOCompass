import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import build_aides
from aides_tab import AidesTab

app = QApplication.instance() or QApplication([])
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def sheet_xml(rows):
    body = "".join(
        "<row>" + "".join(f'<c r="{col}{i}" t="inlineStr"><is><t>{v}</t></is></c>' for col, v in row.items()) + "</row>"
        for i, row in enumerate(rows, 1))
    return f'<worksheet xmlns="{MAIN}"><sheetData>{body}</sheetData></worksheet>'


class AidesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def make_json(self):
        xlsx = self.dir / "a.xlsx"
        roster = [{"B": "title"}, {"B": "Aide Name", "C": "Tier", "E": "Category", "J": "Skill Boosts (+1)", "L": "Owned?"},
                  {"B": "Romana", "C": "S-Tier", "E": "Adventure", "J": "Unlock +1 (verify others), Search +2", "L": "No"}, {"B": "Davide", "C": "A-Tier", "E": "Trade"}]
        pairs = [{"B": "Playstyle", "C": "Budget"}, {"B": "Adventure", "C": "F2P"}, {"B": "Full builds"},
                 {"B": "Roster Build", "C": "Slot 1 (Active)"}, {"B": "F2P", "C": "Mei"}]
        with zipfile.ZipFile(xlsx, "w") as z:
            z.writestr("xl/workbook.xml", f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets>'
                       '<sheet name="All Aides Master Roster" r:id="a"/>'
                       '<sheet name="Recommended Aide Pairings" r:id="b"/></sheets></workbook>')
            z.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="a" Target="worksheets/1.xml"/>'
                       '<Relationship Id="b" Target="/xl/worksheets/2.xml"/></Relationships>')
            z.writestr("xl/worksheets/1.xml", sheet_xml(roster))
            z.writestr("xl/worksheets/2.xml", sheet_xml(pairs))
        build_aides.build(xlsx, self.dir / "aides.json")
        return self.dir / "aides.json"

    def test_build_and_filter(self):
        path = self.make_json()
        self.assertEqual(2, len(json.loads(path.read_text(encoding="utf-8"))["aides"]))
        tab = AidesTab(path, self.dir / "tiers.json")
        tab.search.setText("rom")
        self.assertEqual("1 of 2", tab.count.text())
        tab.search.setText("")
        tab.combos["Tier"].setCurrentIndex(tab.combos["Tier"].findData("A-Tier"))
        self.assertTrue(tab.table.isRowHidden(0))
        self.assertFalse(tab.table.isRowHidden(1))

    def test_tier_choice_is_saved_and_reset(self):
        path, saved = self.make_json(), self.dir / "tiers.json"
        tab = AidesTab(path, saved)
        tab.tier_boxes[1].setCurrentText("S-Tier")
        self.assertEqual({"Davide": "S-Tier"}, json.loads(saved.read_text(encoding="utf-8")))
        again = AidesTab(path, saved)
        self.assertEqual("S-Tier", again.tier_boxes[1].currentText())
        again.combos["Tier"].setCurrentIndex(again.combos["Tier"].findData("S-Tier"))
        self.assertEqual("2 of 2", again.count.text())
        again.reset_button.click()
        self.assertEqual("A-Tier", again.tier_boxes[1].currentText())
        self.assertEqual("1 of 2", again.count.text())
        self.assertEqual({}, json.loads(saved.read_text(encoding="utf-8")))
        saved.write_text("[", encoding="utf-8")
        self.assertEqual("A-Tier", AidesTab(path, saved).tier_boxes[1].currentText())
        self.assertTrue((self.dir / "tiers.json.bad").exists())

    def test_filtered_out_row_does_not_pass_focus_to_the_next_aide(self):
        tab = AidesTab(self.make_json(), self.dir / "tiers.json")
        tab.show()
        tab.activateWindow()
        tab.combos["Tier"].setCurrentIndex(tab.combos["Tier"].findData("S-Tier"))
        tab.tier_boxes[1].setCurrentText("S-Tier")  # both rows now shown
        tab.tier_boxes[0].setFocus()
        QTest.keyClick(tab.tier_boxes[0], Qt.Key_Down)  # row 0 leaves the S-Tier filter
        self.assertTrue(tab.table.isRowHidden(0))
        self.assertFalse(tab.tier_boxes[1].hasFocus())
        self.assertEqual("", tab.detail.toPlainText())

    def test_skill_boost_filter(self):
        tab = AidesTab(self.make_json(), self.dir / "tiers.json")
        self.assertEqual(["All skills", "Search", "Unlock"], [tab.skill.itemText(i) for i in range(tab.skill.count())])
        tab.skill.setCurrentIndex(tab.skill.findData("Unlock"))
        self.assertEqual("1 of 2", tab.count.text())
        self.assertTrue(tab.table.isRowHidden(1))

    def test_sort_and_show_on_map(self):
        tab = AidesTab(self.make_json(), self.dir / "tiers.json", {"Lisbon": (10, 20), "Venice": (30, 40)})
        tab.aides[1]["Acquisition / Hiring Port"] = "Venice, Lisbon (verify)"
        order = lambda: [tab.aides[tab.table.verticalHeader().logicalIndex(i)]["Aide Name"] for i in range(2)]
        tab.sort_by(0)
        self.assertEqual(["Davide", "Romana"], order())
        tab.sort_by(0)
        self.assertEqual(["Romana", "Davide"], order())
        tab.sort_by(1)  # S before A
        self.assertEqual(["Romana", "Davide"], order())
        pins = []
        tab.pinRequested.connect(lambda *a: pins.append(a))
        tab.table.selectRow(1)
        self.assertEqual(["Show Venice on map", "Show Lisbon on map"], [b.text() for b in tab.pin_buttons])
        tab.pin_buttons[1].click()
        self.assertEqual([("Lisbon", 10.0, 20.0)], pins)
        tab.table.selectRow(0)
        self.assertEqual([], tab.pin_buttons)

    def test_sorted_rows_tab_in_their_order_and_st_is_saint(self):
        tab = AidesTab(self.make_json(), self.dir / "tiers.json", {"Saint Petersburg": (1, 2)})
        tab.sort_by(0)  # Davide (row 1) now shows above Romana (row 0)
        self.assertIs(tab.tier_boxes[0], tab.tier_boxes[1].nextInFocusChain())
        tab.aides[0]["Acquisition / Hiring Port"] = "St. Petersburg (Rec. Letter No. 11)"
        self.assertEqual(["Saint Petersburg"], tab.cities(tab.aides[0]))

    def test_semicolons_require_every_part(self):
        tab = AidesTab(self.make_json(), self.dir / "tiers.json")
        for text, shown in (("unlock;search", 1), (" Unlock ;  search +2 ; ", 1), ("unlock; trade", 0),
                            ("search unlock", 1), ("+2 unlock;", 0), (";", 2)):
            tab.search.setText(text)
            self.assertEqual(f"{shown} of 2", tab.count.text(), text)

    def test_owned_tracker_is_not_imported(self):
        data = json.loads(self.make_json().read_text(encoding="utf-8"))
        self.assertTrue(data["aides"])
        self.assertFalse(any("Owned?" in aide for aide in data["aides"]))

    def test_stacked_tables_stay_separate(self):
        rows = [{"B": "Playstyle", "C": "Budget"}, {"B": "Adventure", "C": "F2P"}, {"B": "Full builds"},
                {"B": "Roster Build", "C": "Slot 1 (Active)"}, {"B": "F2P", "C": "Mei"}]
        self.assertEqual([{"Playstyle": "Adventure", "Budget": "F2P"}], build_aides.table(rows, "Playstyle"))
        self.assertEqual([{"Roster Build": "F2P", "Slot 1 (Active)": "Mei"}], build_aides.table(rows, "Roster Build"))

    def test_search_ignores_owned_tracker(self):
        tab = AidesTab(self.make_json(), self.dir / "tiers.json")
        tab.search.setText("no")
        self.assertEqual("0 of 2", tab.count.text())

    def test_bad_files_show_message(self):
        path = self.dir / "aides.json"
        for text in ("{", "[]", '{"aides": [1]}',
                     '{"aides": [{"Aide Name": 5}]}'):
            path.write_text(text, encoding="utf-8")
            self.assertFalse(hasattr(AidesTab(path, self.dir / "tiers.json"), "table"), text)

    def test_missing_file_shows_message(self):
        AidesTab(self.dir / "nope.json", self.dir / "tiers.json")


if __name__ == "__main__":
    unittest.main()
