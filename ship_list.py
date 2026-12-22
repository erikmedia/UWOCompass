"""The ship list, read from a published Google Sheet.

    python ship_list.py     # refresh the copy packed with the app (data/ships.json)
"""
import csv
import io
import json
import os
from datetime import date
from pathlib import Path

from paths import APP_DIR
from updater import _open

SHEET = ("https://docs.google.com/spreadsheets/d/e/2PACX-1vTBOX-vHd-PjS3ofDHCXF-d4clPgMjKvNSJbONQp-k2wZALtPKKoO86m"
         "uXhJVxijyoMtfQthBQaRlzL/pub?gid=0&single=true&output=csv")
MAX_BYTES = 5_000_000
YES_NO = {"〇": "Yes", "○": "Yes", "--": "No"}


def parse(text):
    """{columns, rows} from the sheet's CSV. ValueError if it does not look like the ship list."""
    table = list(csv.reader(io.StringIO(text)))
    head = next((i for i, row in enumerate(table[:10]) if row[:2] == ["#", "Ship Name"]), None)
    if head is None:
        raise ValueError("this is not the ship list")
    columns = [" ".join(c.split()) for c in table[head]]
    rows = []
    for row in table[head + 1:]:
        if len(row) == len(columns) and row[0].isdigit() and row[1].strip():
            rows.append([YES_NO.get(cell.strip(), cell.strip()) for cell in row])
    if not rows:
        raise ValueError("the ship list is empty")
    return {"columns": columns, "rows": rows}


def read(path):
    """A saved list {updated, columns, rows}, or None if missing or damaged."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        width = len(data["columns"])
        date.fromisoformat(data["updated"])
        if data["columns"][:2] == ["#", "Ship Name"] and all(isinstance(c, str) for c in data["columns"]) and \
                data["rows"] and all(len(r) == width and all(isinstance(c, str) for c in r) for r in data["rows"]):
            return data
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def load(packed, saved):
    """The newer of the packed and the downloaded list."""
    found = [d for d in (read(saved), read(packed)) if d]
    return max(found, key=lambda d: d["updated"]) if found else None


def save(data, path):
    part = str(path) + ".tmp"
    Path(part).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(part, path)


def fetch(current=None):
    """Download the sheet. A list much shorter than `current` is taken as broken."""
    with _open(SHEET) as reply:
        raw = reply.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("the file is too large")
    data = parse(raw.decode("utf-8-sig"))
    if current and len(data["rows"]) < 0.9 * len(current["rows"]):
        raise ValueError("the new list is much shorter than the one you have")
    data["updated"] = date.today().isoformat()
    return data


def changes(old, new):
    """(ships added, ships whose stats changed), matched by name."""
    before = {r[1]: r[1:] for r in old["rows"]}
    added = sum(r[1] not in before for r in new["rows"])
    changed = sum(r[1] in before and before[r[1]] != r[1:] for r in new["rows"])
    return added, changed


if __name__ == "__main__":
    ships = fetch(read(APP_DIR / "data" / "ships.json"))
    save(ships, APP_DIR / "data" / "ships.json")
    print(len(ships["rows"]), "ships")
