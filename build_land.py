"""data/raw/land_tables.json (the wiki's region tables) -> data/land.json.

land_tables.json is {region page: rows}, each row eight cells with "|" between lines:
area, landing point, location, landmarks, collection, procurement, search, enemy.
Text: https://unchartedwaters.fandom.com/wiki/Land_Areas, CC-BY-SA.
"""
import json
import re
import sys

from core import MAP_COORD_H, MAP_COORD_W
from paths import APP_DIR

LISTS = ["landmarks", "collection", "procurement", "search", "enemies"]


def items(cell):
    """One entry per line or comma, keeping commas inside brackets."""
    parts = re.split(r"\||,(?![^()]*\))", cell)
    return [p for p in (s.strip(" <>\xa0") for s in parts) if p not in ("", "?", "-")]


def coords(text):
    for x, y in re.findall(r"(\d+),\s*(\d+)", text):
        if int(x) < MAP_COORD_W and int(y) < MAP_COORD_H:
            return int(x), int(y)
    return None


def parse(tables):
    points = []
    for region, rows in tables.items():
        for row in rows:
            if len(row) != 8 or row[0] == "Area Name" or not row[1].strip():
                continue
            names = row[1].split("|")  # the point, its wiki page, sometimes a note
            point = {"region": region.replace("_-_", " / ").replace("_", " "),
                     "area": row[0].replace("|", " "), "name": names[0],
                     "page": names[1] if len(names) > 1 else names[0],
                     "reach": row[2].replace("|", " / "), "at": coords(row[2])}
            point.update(zip(LISTS, map(items, row[3:])))
            points.append(point)
    return points


if __name__ == "__main__":
    source = APP_DIR / "data" / "raw" / "land_tables.json"
    if not source.exists():
        sys.exit("Missing {}".format(source))
    points = parse(json.loads(source.read_text(encoding="utf-8")))
    (APP_DIR / "data" / "land.json").write_text(
        json.dumps(points, ensure_ascii=False, indent=1), encoding="utf-8")
    print("{} landing points, {} with map coordinates".format(
        len(points), sum(1 for p in points if p["at"])))
