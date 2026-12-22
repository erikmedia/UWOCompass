"""Refresh the data packed with the app, in one step:

    python update_data.py

Downloads the latest sources, rebuilds data/ships.json, data/shipbuild.json and data/recipes.json,
and prints what changed. Nothing is written unless every source reads properly.
"""
import json
import sys

import build_recipes
import build_shipbuild
import ship_list
from paths import APP_DIR
from updater import _open

SITE = "https://solardb.pages.dev/"
MAX_BYTES = 60_000_000


def sizes(shipbuild, recipes):
    return {"calculator ships": len(shipbuild["ships"]), "calculator parts": len(shipbuild["parts"]),
            "hull materials": len(shipbuild["materials"]), "recipe books": len(recipes["books"]),
            "recipes": sum(len(b["recipes"]) for b in recipes["books"])}


def shrunk(old, new):
    """Names of the counts that fell by more than a tenth: a sign the source broke."""
    return [name for name, count in old.items() if new[name] < 0.9 * count]


def read(path, empty):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty


def write(path, data):
    ship_list.save(data, path)  # whole file or nothing


def main(data_dir=APP_DIR / "data"):
    current_ships = ship_list.read(data_dir / "ships.json")
    old = sizes(read(data_dir / "shipbuild.json", {"ships": [], "parts": [], "materials": []}),
                read(data_dir / "recipes.json", {"books": []}))
    try:
        with _open(SITE) as reply:
            page = reply.read(MAX_BYTES + 1)
    except OSError as error:
        sys.exit("Could not download ({}). Nothing was changed.".format(error))
    if len(page) > MAX_BYTES:
        sys.exit("The page is too large. Nothing was changed.")
    try:
        page = page.decode("utf-8")
        shipbuild = build_shipbuild.convert(build_shipbuild.extract(page))
        recipes = build_recipes.convert(build_recipes.extract(page))
        ships = ship_list.fetch(current_ships)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        sys.exit("A source could not be read ({}: {}). Nothing was changed.".format(type(error).__name__, error))
    new = sizes(shipbuild, recipes)
    if shrunk(old, new):
        sys.exit("Much fewer {} than before. Nothing was changed.".format(", ".join(shrunk(old, new))))

    (data_dir / "raw").mkdir(exist_ok=True)
    (data_dir / "raw" / "solardb.html").write_text(page, encoding="utf-8")
    write(data_dir / "shipbuild.json", shipbuild)
    write(data_dir / "recipes.json", recipes)
    write(data_dir / "ships.json", ships)
    for name, count in new.items():
        print("{:18} {:>5} -> {}".format(name, old[name], count))
    added, changed = ship_list.changes(current_ships, ships) if current_ships else (len(ships["rows"]), 0)
    print("ship list: {} ships, {} new, {} changed".format(len(ships["rows"]), added, changed))
    print("Next: run the tests, raise VERSION in app.py and publish a release.")


if __name__ == "__main__":
    main()
