"""Build data/quests.db from data/raw/*.csv."""
import csv
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

import glossary

DATA = Path(__file__).resolve().parent / "data"

SCHEMA = """
CREATE TABLE quests(id INTEGER PRIMARY KEY, name_ja TEXT, name_en TEXT, difficulty INTEGER, era TEXT,
  offer TEXT, cities TEXT, skills TEXT, category TEXT, discovery_ja TEXT, reward_ja TEXT, notes_ja TEXT,
  notes_en TEXT, updated TEXT, series_ja TEXT, series_no INTEGER, discovery_en TEXT, reward_en TEXT, series_en TEXT);
CREATE TABLE quest_city(quest_id INTEGER, city TEXT);
CREATE TABLE quest_skill(quest_id INTEGER, skill TEXT, rank INTEGER);
CREATE TABLE prereq(quest_id INTEGER, prereq_id INTEGER, PRIMARY KEY(quest_id, prereq_id));
CREATE TABLE town(name_en TEXT PRIMARY KEY, name_ja TEXT, x INTEGER, y INTEGER);
CREATE INDEX quest_city_i ON quest_city(city);
CREATE INDEX quest_skill_i ON quest_skill(skill);
CREATE INDEX prereq_i ON prereq(prereq_id);
"""


def read_csv(path):
    """Rows as dicts. The files are cp932, tab separated, unquoted."""
    with open(path, encoding="cp932", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def split(value):
    return [v.strip() for v in value.split(",") if v.strip()]


def number(value):
    return int(value) if value.strip() else None


# A hedged mention ("...が必要か？") is a player's guess, not a prerequisite.
HEDGED = re.compile(r"[?？]|かも|不要|不明|思われ")


def build(raw=DATA / "raw", db_path=DATA / "quests.db", translations=DATA / "translations.json"):
    """Write the database and return a dict of counts and unknown values."""
    raw, db_path, translations = Path(raw), Path(db_path), Path(translations)
    extra = json.loads(translations.read_text(encoding="utf-8")) if translations.exists() else {}
    unknown = {}

    def en(table, kind, value):
        if value and value not in table:
            unknown.setdefault(kind, set()).add(value)
        return table.get(value, value)

    rows = read_csv(raw / "quests.csv")
    ids = {int(r["ID"]) for r in rows}
    by_name = {}
    for r in rows:
        by_name.setdefault(r["クエスト名・地図名"], []).append(int(r["ID"]))

    tmp = db_path.with_name(db_path.name + ".tmp")
    if tmp.exists():
        tmp.unlink()
    conn = sqlite3.connect(str(tmp))
    conn.executescript(SCHEMA)
    links = set()
    matched, unmatched = 0, []

    for r in rows:
        qid = int(r["ID"])
        cities = [en(glossary.CITIES, "city", c) for c in split(r["オファー都市"])]
        skills = []
        for s in split(r["必要スキル"]):
            m = re.fullmatch(r"(.+?)\s*(?:[(（](\d+)[)）])?", s)
            skills.append((en(glossary.SKILLS, "skill", m[1]), int(m[2]) if m[2] else None))
        t = extra.get(str(qid), {})
        conn.execute("INSERT INTO quests VALUES (%s,NULL,NULL,NULL)" % ",".join("?" * 16), (
            qid, r["クエスト名・地図名"], t.get("name"), number(r["難易度"]),
            en(glossary.ERAS, "era", r["クロノクエスト"]),
            en(glossary.OFFERS, "offer", r["オファー方法"]),
            ", ".join(cities),
            ", ".join(n if k is None else "%s %d" % (n, k) for n, k in skills),
            en(glossary.CATEGORIES, "category", r["発見物種類"]),
            r["発見物"], r["入手アイテム"], re.sub(r"<br\s*/?>", "\n", r["備考"]).replace("&quote;", '"'),
            t.get("notes"), r["最終更新日時"], r["連続クエスト名"], number(r["順序"])))
        conn.executemany("INSERT INTO quest_city VALUES (?,?)", [(qid, c) for c in cities])
        conn.executemany("INSERT INTO quest_skill VALUES (?,?,?)", [(qid,) + s for s in skills])

        before = [int(v.split(":")[0]) for v in split(r["前提クエスト"])]
        links.update((qid, p) for p in before)
        links.update((int(v.split(":")[0]), qid) for v in split(r["後続クエスト"]))
        if not before:
            sure = "\n".join(line for line in re.split(r"<br\s*/?>", r["備考"]) if not HEDGED.search(line))
            for name in re.findall(r"前提クエスト「([^」]+)」", sure):
                found = by_name.get(name, [])
                if len(found) == 1:  # an ambiguous name is not guessed
                    matched += 1
                    links.add((qid, found[0]))
                else:
                    unmatched.append((qid, name, len(found)))

    links = {(q, p) for q, p in links if q != p and q in ids and p in ids}
    conn.executemany("INSERT INTO prereq VALUES (?,?)", sorted(links))

    terms = translations.with_name("terms.json")  # {Japanese: English}
    if terms.exists():
        pairs = json.loads(terms.read_text(encoding="utf-8")).items()
        for column in ("discovery", "reward", "series"):
            conn.execute("CREATE INDEX idx_%s ON quests(%s_ja)" % (column, column))
            conn.executemany("UPDATE quests SET %s_en = ? WHERE %s_ja = ?" % (column, column),
                             [(en_, ja) for ja, en_ in pairs])

    for r in read_csv_towns(raw / "towns.csv"):
        name = en(glossary.CITIES, "town", r[1])
        if r[3] and r[4]:
            conn.execute("INSERT INTO town VALUES (?,?,?,?)", (name, r[1], int(r[3]), int(r[4])))

    discovery = raw / "discovery_items.csv"
    if discovery.exists():  # not stored; only checked against the glossary
        for r in read_csv(discovery):
            en(glossary.CATEGORIES, "category", r["種別"])

    conn.commit()
    counts = {t: conn.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]
              for t in ("quests", "quest_city", "quest_skill", "prereq", "town")}
    conn.close()
    os.replace(str(tmp), str(db_path))
    return {"counts": counts, "unknown": unknown, "notes_matched": matched, "notes_unmatched": unmatched}


def read_csv_towns(path):
    """towns.csv has no header row: id, name, area, x, y, ..."""
    with open(path, encoding="cp932", newline="") as f:
        return list(csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")  # redirected Windows output can't encode Japanese
    result = build()
    print("Rows:", result["counts"])
    print("Prerequisites from notes: %d matched, %d not matched"
          % (result["notes_matched"], len(result["notes_unmatched"])))
    for qid, name, n in result["notes_unmatched"]:
        print("  quest %d: %s (%d quests with that name)" % (qid, name, n))
    for kind, values in sorted(result["unknown"].items()):
        print("Unknown %s: %s" % (kind, ", ".join(sorted(values))))
    if not result["unknown"]:
        print("Unknown values: none")
