import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtWidgets import QApplication

import ship_list
from ships_tab import ShipsTab

app = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parent.parent

HEAD = ',,,\r\n#,Ship Name,Size,"Base\nDura.",Cash Ship\r\n'
CSV = HEAD + "1,Barca,Lgt,20,--\r\n2,Caravel,Lgt,130,〇\r\n,Name only,,,\r\n"


def parsed(text, updated="2026-01-01"):
    return dict(ship_list.parse(text), updated=updated)


class ShipListTest(unittest.TestCase):
    def test_parse(self):
        data = ship_list.parse(CSV)
        self.assertEqual(data["columns"], ["#", "Ship Name", "Size", "Base Dura.", "Cash Ship"])
        self.assertEqual(data["rows"], [["1", "Barca", "Lgt", "20", "No"], ["2", "Caravel", "Lgt", "130", "Yes"]])
        for bad in ("<html>moved</html>", HEAD):
            with self.assertRaises(ValueError):
                ship_list.parse(bad)

    def test_fetch_refuses_a_shorter_list(self):
        with mock.patch("ship_list._open", return_value=io.BytesIO(CSV.encode())):
            with self.assertRaises(ValueError):
                ship_list.fetch({"rows": [[]] * 10})

    def test_newest_list_wins_and_damaged_ones_are_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            packed, saved = Path(folder) / "packed.json", Path(folder) / "saved.json"
            ship_list.save(parsed(CSV, "2026-02-01"), packed)
            ship_list.save(parsed(CSV, "2026-01-01"), saved)
            self.assertEqual(ship_list.load(packed, saved)["updated"], "2026-02-01")
            for damaged in ('{"updated": "9999-99-99"}', '{"updated": "9999-01-01", "columns": [], "rows": [[]]}',
                            '{"updated": "9999-01-01", "columns": ["#", 1], "rows": [["1", "x"]]}'):
                saved.write_text(damaged)
                self.assertEqual(ship_list.load(packed, saved)["updated"], "2026-02-01")

    def test_odd_digits_do_not_break_the_tab(self):
        with tempfile.TemporaryDirectory() as folder:
            packed = Path(folder) / "packed.json"
            ship_list.save(parsed(CSV.replace(",20,", ",²,")), packed)  # isdigit() but not int()
            self.assertEqual(ShipsTab(packed, Path(folder) / "saved.json").count.text(), "2 of 2")

    def test_tab_update_sort_and_filter(self):
        with tempfile.TemporaryDirectory() as folder:
            packed, saved = Path(folder) / "packed.json", Path(folder) / "saved.json"
            ship_list.save(parsed(CSV), packed)
            tab = ShipsTab(packed, saved)
            tab.table.sortItems(3)
            self.assertEqual(tab.table.item(0, 1).text(), "Barca")  # 20 before 130: numbers, not text
            tab.search.setText("carav")
            self.assertEqual(tab.count.text(), "1 of 2")
            tab.search.clear()
            tab.fetched(parsed(CSV.replace("Barca,Lgt,20", "Barca,Lgt,25") + "3,Cog,Lgt,50,--\r\n"))
            self.assertIn("1 new ships, 1 changed.", tab.status.text())
            self.assertEqual(tab.table.rowCount(), 3)
            self.assertEqual(len(ship_list.read(saved)["rows"]), 3)
            tab.fetched(OSError("offline"))
            self.assertIn("kept your current list", tab.status.text())
            self.assertEqual(tab.table.rowCount(), 3)

    def test_packed_list(self):
        self.assertGreater(len(ship_list.read(ROOT / "data" / "ships.json")["rows"]), 1000)


if __name__ == "__main__":
    unittest.main()
