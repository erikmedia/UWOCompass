"""data/raw/solardb.html (a saved copy of https://solardb.pages.dev/) -> data/shipbuild.json.

Only the free-style shipbuilding numbers are taken.
"""
import json
import sys

from paths import APP_DIR


def extract(page):
    start = page.index("const EMB=") + len("const EMB=")
    return json.JSONDecoder().raw_decode(page, start)[0]["fs_calc"]


def convert(calc):
    """Keep what the calculator reads; stats become ints keyed by their position."""
    return {
        "stats": calc["stats"],
        "classes": {k: {"name": c["nome"], "limit": c["lim"]} for k, c in calc["classes"].items()},
        "materials": [{"name": m["nome"], "vsail": m["v"], "hsail": m["h"], "durability": m["d"]}
                      for m in calc["materiais"]],
        "ships": sorted(({"name": s["nome"], "class": s["prof"], "base": s["base"]} for s in calc["navios"]),
                        key=lambda s: s["name"].casefold()),
        "parts": sorted(({"name": p["nome"], "slot": p["slot"], "sizes": p["tam"],
                          "stats": {k: [int(v[0]), int(v[1])] for k, v in p["st"].items()}}
                         for p in calc["partes"] if not p["mat"]),  # paneling is the hull material
                        key=lambda p: p["name"].casefold()),
    }


def main():
    source = APP_DIR / "data" / "raw" / "solardb.html"
    if not source.exists():
        sys.exit("Save https://solardb.pages.dev/ as {} first.".format(source))
    data = convert(extract(source.read_text(encoding="utf-8")))
    target = APP_DIR / "data" / "shipbuild.json"
    target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("{} ships, {} parts, {} materials".format(len(data["ships"]), len(data["parts"]), len(data["materials"])))


if __name__ == "__main__":
    main()
