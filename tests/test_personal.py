import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtWidgets import QApplication

import quest_tab
from land_tab import LandTab
from personal_tab import PersonalTab

app = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parent.parent


class PersonalTabTest(unittest.TestCase):
    def test_counts_follow_the_ticks(self):
        with tempfile.TemporaryDirectory() as folder:
            quests = quest_tab.QuestTab(str(ROOT / "data" / "quests.db"), os.path.join(folder, "q.json"), [])
            land = LandTab(ROOT / "data" / "land.json", folder, os.path.join(folder, "l.json"))
            tab = PersonalTab(quests, land)
            rows = {name: (done, total) for name, done, total in tab.counts()}
            self.assertEqual(list(rows), ["Adventure", "Merchant", "Maritime", "Dungeons", "Treasure Hunt",
                                          "Royal Order", "Landing points"])
            self.assertEqual(rows["Adventure"], (0, 2796))
            self.assertEqual(rows["Royal Order"][1], 180)
            adventure = quests.conn.execute("SELECT id FROM quests WHERE offer='Adventure Quest'").fetchone()[0]
            biology = quests.conn.execute("SELECT id FROM quests WHERE offer='Biology'").fetchone()[0]
            quests.set_done(adventure, True)
            quests.set_done(biology, True)  # not one of the six: saved, not counted
            self.assertEqual(tab.counts()[0][1], 1)
            self.assertIn("1 of", tab.overall.text())
            self.assertEqual(tab.progress["Adventure"].value(), 1)
            land.table.selectRow(0)
            land.visited_box.click()
            self.assertEqual(tab.counts()[-1][1], 1)
            self.assertEqual(tab.donut.done, 1)

    def test_missing_data_shows_zeros(self):
        with tempfile.TemporaryDirectory() as folder:
            quests = quest_tab.QuestTab(os.path.join(folder, "none.db"), os.path.join(folder, "q.json"), [])
            land = LandTab(os.path.join(folder, "none.json"), folder, os.path.join(folder, "l.json"))
            tab = PersonalTab(quests, land)
            self.assertTrue(all(done == total == 0 for _, done, total in tab.counts()))


if __name__ == "__main__":
    unittest.main()
