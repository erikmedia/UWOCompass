import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build_db  # noqa: E402
import glossary  # noqa: E402
import questdb  # noqa: E402

HEADER = ["ID", "クエスト名・地図名", "難易度", "クロノクエスト", "オファー方法", "オファー都市", "必要スキル",
          "発見物種類", "発見物", "入手アイテム", "備考", "最終更新日時", "連続クエスト名", "順序",
          "前提クエスト", "後続クエスト"]


def quest(qid, name, **fields):
    row = dict.fromkeys(HEADER, "")
    row.update({"ID": str(qid), "クエスト名・地図名": name}, **fields)
    return [row[h] for h in HEADER]


def write(path, rows):
    path.write_bytes("".join("\t".join(r) + "\r\n" for r in rows).encode("cp932"))


class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        raw = Path(cls.dir.name)
        write(raw / "quests.csv", [
            HEADER,
            # 1 -> 2 -> 3 -> 1 is a cycle; 4 sits after 3
            quest(1, "一", 必要スキル="探索(7),ギリシャ語", オファー都市="ロンドン,アテネ",
                  オファー方法="冒険クエスト", 前提クエスト="3:三,1:一,99:無", 備考='a<br>b &quote;c'),
            quest(2, "二", 必要スキル="考古学(9)", 後続クエスト="3:三", 発見物="宝", 連続クエスト名="連"),
            quest(3, "三", 前提クエスト="", 後続クエスト="4:四"),
            quest(4, "四", 必要スキル="謎(2)"),
            quest(5, "五", 備考="前提クエスト「四」<br>前提クエスト「無い」<br>※前提クエスト「二」が必要か？"),
        ])
        # 2 needs 1, closing the cycle 1 <- 3 <- 2 <- 1
        rows = (raw / "quests.csv").read_bytes().decode("cp932").split("\r\n")
        cells = rows[2].split("\t")
        cells[14] = "1:一"
        rows[2] = "\t".join(cells)
        (raw / "quests.csv").write_bytes("\r\n".join(rows).encode("cp932"))
        write(raw / "towns.csv", [["1", "ロンドン", "x", "16324", "2418"], ["2", "パリ", "x", "", ""]])
        (raw / "t.json").write_text('{"1": {"name": "First Quest"}}', encoding="utf-8")
        (raw / "terms.json").write_text('{"宝": "Treasure", "連": "Chain"}', encoding="utf-8")
        cls.result = build_db.build(raw, raw / "q.db", raw / "t.json")
        cls.conn = questdb.connect(raw / "q.db")

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        cls.dir.cleanup()

    def ids(self, rows):
        return [r["id"] for r in rows]

    def test_translation_and_fields(self):
        q = questdb.get(self.conn, 1)
        self.assertEqual(q["skills"], "Search 7, Greek")
        self.assertEqual(q["cities"], "London, Athens")
        self.assertEqual(q["name_en"], "First Quest")
        self.assertEqual(q["notes_ja"], 'a\nb "c')
        self.assertIsNone(q["notes_en"])
        self.assertIsNone(questdb.get(self.conn, 999))

    def test_term_translations(self):
        q = questdb.get(self.conn, 2)
        self.assertEqual((q["discovery_en"], q["series_en"], q["reward_en"]), ("Treasure", "Chain", None))
        self.assertEqual(self.ids(questdb.search(self.conn, "treasure")), [2])

    def test_ranks_and_unknowns(self):
        ranks = self.conn.execute("SELECT skill, rank FROM quest_skill WHERE quest_id=1 ORDER BY skill")
        self.assertEqual([tuple(r) for r in ranks], [("Greek", None), ("Search", 7)])
        self.assertEqual(self.result["unknown"], {"skill": {"謎"}})

    def test_prerequisites(self):
        links = {tuple(r) for r in self.conn.execute("SELECT quest_id, prereq_id FROM prereq")}
        self.assertEqual(links, {(1, 3), (2, 1), (3, 2), (4, 3), (5, 4)})
        self.assertEqual(self.result["notes_matched"], 1)
        self.assertEqual(self.result["notes_unmatched"], [(5, "無い", 0)])

    def test_chain_cycle(self):
        self.assertEqual(self.ids(questdb.chain(self.conn, 1)), [2, 3])
        self.assertEqual(self.ids(questdb.chain(self.conn, 5))[-2:], [3, 4])
        self.assertEqual(sorted(self.ids(questdb.chain(self.conn, 5))), [1, 2, 3, 4])
        self.assertEqual(self.ids(questdb.followups(self.conn, 3)), [1, 4])

    def test_search_filters(self):
        self.assertEqual(self.ids(questdb.search(self.conn, skill="Search")), [1])
        self.assertEqual(self.ids(questdb.search(self.conn, skill="Archaeology")), [2])
        self.assertEqual(self.ids(questdb.search(self.conn, skill="Search", city="Athens",
                                                 offer="Adventure Quest", text="first")), [1])
        self.assertEqual(self.ids(questdb.search(self.conn, skill="Search", text="二")), [])
        self.assertEqual(len(questdb.search(self.conn)), 5)
        self.assertEqual(questdb.search(self.conn, reward="zzz-no-such-reward"), [])
        self.conn.execute("UPDATE quests SET reward_en = 'Crystal 11, Letter' WHERE id = 1")
        self.assertEqual(self.ids(questdb.search(self.conn, reward="CRYSTAL")), [1])
        self.assertEqual(self.ids(questdb.search(self.conn, reward="crystal", skill="Archaeology")), [])
        self.conn.execute("UPDATE quests SET reward_en = NULL WHERE id = 1")
        offers, cities, skills = questdb.filters(self.conn)
        self.assertEqual((offers, cities), (["Adventure Quest"], ["Athens", "London"]))
        self.assertIn("Greek", skills)

    def test_english_names_are_distinct(self):
        for table in (glossary.SKILLS, glossary.CITIES, glossary.OFFERS, glossary.ERAS, glossary.CATEGORIES):
            self.assertEqual(len(set(table.values())), len(table))


if __name__ == "__main__":
    unittest.main()
