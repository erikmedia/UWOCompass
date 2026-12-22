import json
import os
import sqlite3
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import quest_tab

app = QApplication.instance() or QApplication([])

SCHEMA = """
CREATE TABLE quests(id INTEGER PRIMARY KEY, name_ja TEXT, name_en TEXT, difficulty INTEGER, era TEXT, offer TEXT,
  cities TEXT, skills TEXT, category TEXT, discovery_ja TEXT, reward_ja TEXT, notes_ja TEXT,
  notes_en TEXT, updated TEXT, series_ja TEXT, series_no INTEGER, discovery_en TEXT, reward_en TEXT, series_en TEXT);
CREATE TABLE quest_city(quest_id, city TEXT);
CREATE TABLE quest_skill(quest_id, skill TEXT, rank INTEGER);
CREATE TABLE prereq(quest_id, prereq_id);
CREATE TABLE town(name_en TEXT PRIMARY KEY, name_ja TEXT, x INTEGER, y INTEGER);
"""


def make_db(path):
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    quests = [(1, "最初", "First Voyage", "London", "Search 1", "メモ & <b>x</b>\n二行目", None),
              (2, "次", None, "Athens, Nowhere", "Archaeology 9, Greek", "手順", None),
              (3, "<img src=x>", None, "London", "Search 7", "原文", "English <i>notes</i>"),
              (4, "先", "Sequel", "London", "", "", None)]
    for i, ja, en, cities, skills, notes, notes_en in quests:
        conn.execute("INSERT INTO quests(id,name_ja,name_en,difficulty,era,offer,cities,skills,notes_ja,notes_en,"
                     "series_ja,series_no) VALUES(?,?,?,3,'Age','Guild',?,?,?,?,'連作',?)",
                     (i, ja, en, cities, skills, notes, notes_en, i))
        conn.executemany("INSERT INTO quest_city VALUES(?,?)", [(i, c) for c in cities.split(", ")])
        conn.execute("INSERT INTO quest_skill VALUES(?,'Search',1)", (i,))
    conn.executemany("INSERT INTO prereq VALUES(?,?)", [(3, 2), (2, 1), (4, 3)])
    conn.executemany("INSERT INTO town VALUES(?,?,?,?)",
                     [("London", "ロンドン", 100, 200), ("Athens", "アテネ", 300, 400)])
    conn.commit()
    conn.close()


class QuestTabTest(unittest.TestCase):
    def test_chain_membership_and_chains_that_need_a_quest(self):
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE quests SET series_ja='', series_no=NULL WHERE id=1")  # needed first, not a part
        conn.commit()
        conn.close()
        tab = self.make_tab()
        tab.show_quest(1)
        self.assertEqual(0, tab.chain_list.count())
        ids = [tab.required_list.item(n).data(Qt.UserRole) for n in range(tab.required_list.count())]
        self.assertEqual([None, 2, 3, 4], ids)
        tab.required_list.item(2).setCheckState(Qt.Checked)
        self.assertIn(3, tab.done)
        tab.show_quest(3)
        self.assertEqual("Part of the 連作 chain (3 quests)", tab.chain_header.text())
        self.assertTrue(tab.chain_list.item(1).text().endswith("← this quest"))
        self.assertTrue(tab.chain_list.item(1).font().bold())
        self.assertEqual(0, tab.required_list.count())

    def test_needed_for_list_fits_its_short_sub_heading_and_one_quest_chain(self):
        conn = sqlite3.connect(self.db)
        conn.execute("UPDATE quests SET series_ja='', series_no=NULL WHERE id IN (1, 2, 3)")
        conn.execute("UPDATE quests SET series_no=NULL WHERE id=4")  # a chain of one, like 別世界
        conn.commit()
        conn.close()
        tab = self.make_tab()
        tab.show_quest(1)
        widget = tab.required_list
        self.assertEqual("連作 chain (1 quest)", widget.item(0).text())
        rows = sum(widget.sizeHintForRow(n) for n in range(widget.count()))
        room = widget.height() - 2 * widget.frameWidth() - widget.horizontalScrollBar().sizeHint().height()
        self.assertGreaterEqual(room, rows)  # both rows show, none cut
        tab.show_quest(4)
        self.assertEqual("Part of the 連作 chain (1 quest)", tab.chain_header.text())

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.db = os.path.join(self.dir.name, "quests.db")
        self.state = os.path.join(self.dir.name, "done.json")
        make_db(self.db)
        self.tab = self.make_tab()

    def make_tab(self):
        tab = quest_tab.QuestTab(self.db, self.state)
        if tab.conn:
            self.addCleanup(tab.conn.close)  # Windows cannot delete an open db
        return tab

    def texts(self, widget):
        return [widget.item(i).text() for i in range(widget.count())]

    def test_missing_db(self):
        path = os.path.join(self.dir.name, "none.db")
        tab = quest_tab.QuestTab(path, self.state)
        self.assertIn("build_db.py", tab.findChild(quest_tab.QLabel).text())
        self.assertFalse(os.path.exists(path))

    def test_search_and_names(self):
        self.assertEqual(self.tab.model.rowCount(), 4)
        self.tab.search_box.setText("Sequel")
        QTest.qWait(300)
        self.assertEqual(self.tab.model.rowCount(), 1)
        self.assertEqual(self.tab.model.index(0).data(), "Sequel")

    def test_reward_search(self):
        self.tab.conn.execute("UPDATE quests SET reward_en = 'Crystal 11' WHERE id = 2")
        self.tab.reward_box.setText("crystal")
        QTest.qWait(300)
        self.assertEqual([r["id"] for r in self.tab.model.rows], [2])
        self.tab.reward_box.clear()
        self.tab.timer.stop()

    def test_detail_is_plain_text(self):
        self.tab.show_quest(3)
        self.assertEqual(self.tab.title_label.text(), "<img src=x>")
        self.assertEqual(self.tab.title_label.textFormat(), Qt.PlainText)
        self.assertEqual(self.tab.info_label.textFormat(), Qt.PlainText)
        self.assertEqual(self.tab.notes.toPlainText(), "English <i>notes</i>")

    def test_original_japanese_toggle(self):
        self.tab.show()
        self.tab.show_quest(1)  # Japanese only: nothing to toggle
        self.assertTrue(self.tab.original_box.isHidden())
        self.tab.show_quest(3)
        box = self.tab.original_box
        self.assertFalse(box.isHidden())
        self.assertTrue(box.focusPolicy() & Qt.TabFocus)
        QTest.keyClick(box, Qt.Key_Space)
        self.assertEqual(self.tab.notes.toPlainText(), "原文")
        self.assertEqual(self.tab.notes_header.text(), "Notes (Japanese)")
        QTest.keyClick(box, Qt.Key_Space)
        self.assertEqual(self.tab.notes.toPlainText(), "English <i>notes</i>")
        self.assertEqual(self.tab.notes_header.text(), "Notes")
        box.setChecked(True)
        self.tab.show_quest(1)
        self.tab.show_quest(3)  # a newly shown quest starts in English
        self.assertFalse(box.isChecked())
        self.assertEqual(self.tab.notes.toPlainText(), "English <i>notes</i>")

    def test_chain_ticks_and_persistence(self):
        self.tab.show_quest(3)
        chain = self.tab.prereq_list
        self.assertEqual(self.texts(chain), ["1. Next: First Voyage — London — Search 1",
                                             "2. 次 — Athens, Nowhere — Archaeology 9, Greek"])
        self.assertEqual(self.tab.followup_list.count(), 1)
        chain.item(0).setCheckState(Qt.Checked)
        self.assertTrue(chain.item(1).text().startswith("2. Next: "))
        self.assertTrue(chain.item(1).font().bold())
        with open(self.state, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {"done": [1]})
        self.assertEqual(self.make_tab().done, {1})

    def test_click_opens_but_ticking_does_not_navigate(self):
        self.tab.resize(1100, 800)
        self.tab.show()
        self.tab.show_quest(3)
        app.processEvents()
        chain = self.tab.prereq_list
        rect = chain.visualItemRect(chain.item(0))
        QTest.mouseClick(chain.viewport(), Qt.LeftButton, pos=QPoint(rect.left() + 10, rect.center().y()))
        QTest.qWait(20)
        self.assertEqual((self.tab.done, self.tab.quest["id"]), ({1}, 3))
        QTest.mouseClick(chain.viewport(), Qt.LeftButton, pos=QPoint(rect.left() + 80, rect.center().y()))
        QTest.qWait(20)
        self.assertEqual(self.tab.quest["id"], 1)
        self.assertTrue(self.tab.done_box.isChecked())
        self.assertEqual(self.tab.results.currentIndex().data(), "✓ First Voyage")

    def test_pins_only_known_towns(self):
        pins = []
        self.tab.pinRequested.connect(lambda *a: pins.append(a))
        self.tab.show_quest(2)
        buttons = [self.tab.pin_layout.itemAt(i).widget() for i in range(self.tab.pin_layout.count())]
        self.assertEqual([b.text() for b in buttons], ["Show Athens on map"])
        buttons[0].click()
        self.assertEqual(pins, [("Athens", 300.0, 400.0)])

    def test_tab_order_follows_the_layout(self):
        self.tab.show()
        self.tab.show_quest(1)
        self.tab.show_quest(2)
        app.processEvents()
        self.tab.info_label.setFocus()
        self.tab.focusNextChild()
        self.assertEqual(app.focusWidget().text(), "Show Athens on map")
        self.tab.focusNextChild()
        self.assertIs(app.focusWidget(), self.tab.chain_list)
        self.tab.focusNextChild()
        self.assertIs(app.focusWidget(), self.tab.prereq_list)

    def test_corrupt_state_is_kept(self):
        with open(self.state, "w") as handle:
            handle.write("{nope")
        self.assertEqual(self.make_tab().done, set())
        self.assertTrue(os.path.exists(self.state + ".bad"))


if __name__ == "__main__":
    unittest.main()
