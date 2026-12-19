"""data/raw/aides.xlsx -> data/aides.json (stdlib only)."""
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def read_sheet(path, name):
    """Rows of one worksheet as {column letter: text} dicts, empty rows skipped."""
    with zipfile.ZipFile(path) as z:
        xml = lambda p: ET.fromstring(z.read(p))
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            shared = ["".join(t.text or "" for t in si.iter(NS + "t")) for si in xml("xl/sharedStrings.xml")]
        targets = {r.get("Id"): r.get("Target") for r in xml("xl/_rels/workbook.xml.rels")}
        sheet = next(s for s in xml("xl/workbook.xml").find(NS + "sheets") if s.get("name") == name)
        target = targets[sheet.get(RID)].lstrip("/")
        rows = []
        for row in xml(target if target.startswith("xl/") else "xl/" + target).iter(NS + "row"):
            cells = {}
            for c in row:
                v = c.find(NS + "v")
                if c.get("t") == "inlineStr":
                    text = "".join(t.text or "" for t in c.iter(NS + "t"))
                elif v is None:
                    text = ""
                else:
                    text = shared[int(v.text)] if c.get("t") == "s" else v.text
                if text:
                    cells[re.sub(r"\d", "", c.get("r"))] = text
            if cells:
                rows.append(cells)
        return rows


def table(rows, first_header):
    """Rows below the header row whose column B is first_header, keyed by header text.

    The table ends at the next title row (text in column B only).
    """
    start = next(i for i, r in enumerate(rows) if r.get("B") == first_header)
    header = rows[start]
    found = []
    for r in rows[start + 1:]:
        if set(r) == {"B"}:
            break
        if r.get("B"):
            found.append({h: r.get(col, "") for col, h in header.items()})
    return found


def build(xlsx, out):
    data = {
        "aides": table(read_sheet(xlsx, "All Aides Master Roster"), "Aide Name"),
    }
    for aide in data["aides"]:
        aide.pop("Owned?", None)  # one player's own tracker: not part of the list
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


if __name__ == "__main__":
    source = DATA / "raw" / "aides.xlsx"
    try:
        result = build(source, DATA / "aides.json")
    except Exception as error:  # missing, damaged or unexpected workbook: say so, no traceback
        sys.exit(f"Could not import {source}: {error!r}")
    print(f"{len(result['aides'])} aides")
