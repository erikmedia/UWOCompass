# UWOCompass
A Windows and Linux companion app for Uncharted Waters Online, with four tabs: the live **Map**, a **Quests** browser, **Landing Points** and an **Aides** list.

## Download

Get the latest version from [Releases](https://github.com/erikmedia/UWOCompass/releases/latest).

- **Windows:** run `UWOCompass.exe`. It is not code-signed, so Windows may warn you: choose "More info", then "Run anyway".
- **Linux:** `chmod +x UWOCompass-x86_64.AppImage`, then run it. See the Linux notes under Running. The Linux build passes its automated checks but has not been tried on a real Linux desktop.

Put the app in a folder of its own: it saves its settings next to itself.

Quests, landing points and aides are included. A `data` folder next to the app, if you make one, is used instead of the built-in files.

The map builds on UWONavi by Lokkedian, a re-creation of GVONavi. The digit reading and map math are ported from their code, and the map and digit images are theirs.

The map uses the "Survey" skill's coordinates to track your position on a 4096x2048 map. The target map can be changed in the config file, [UWOCompass.ini](UWOCompass.ini), which explains its attributes and defaults. With a downloaded app, put your edited copy next to it.

The app locks onto the game window when it starts; if more than one is open, you pick which UWO instance it will pay attention to (and you can reset this by pressing 'l'). This means you don't have to run Survey on your active character.

IMPORTANT: For now, display scaling must be 100%. You can try with more or less, but I can't promise the OCR will be able to read the game coordinates.

The yellow line is the direction of travel. The dashed pink pointer is where your game camera faces, read from the compass at the bottom right; it needs the compass visible.

Quest routes: pick a quest and press "Follow route on map" (or double-click a step). Back and Next on the Map tab move the pin from stop to stop. Places are read from the quest notes, so check the step text.

Aides: click a column header to sort; "Show ... on map" appears when the list names the hiring city.

The bottom bar shows speed (map units per second) and distance sailed since the app opened.

The **Settings** tab switches between the colour and dark maps, resets the distance and shows About. "Add map…" uses your own picture, copied into a `maps` folder next to the app: it must show the whole world with the same edges as the built-in maps and be twice as wide as it is tall (4096x2048 matches).

The window can be made narrow: rows wrap and side panels stack.

Aides search: separate several skills with `;` to find aides that have all of them.

Aides: change any tier from its dropdown; your choices are saved in `aide_tiers.json` next to the app. "Reset tiers" restores the list's own.

"Clear pin" at the top right of the map removes a "Show on map" marker.

Default Hotkeys (Map tab):
r = Re-centre View
c = Clear Track History
l = Lock to new game instance
f = Follow ship on or off

Right-click the map to add a marker (it shows its longitude and latitude and is remembered), copy the coordinates under the pointer, remove a marker or clear them all.

The **Ship List** tab lists every ship and its stats. **Check for ship updates** fetches the newest list; the app only does so when you press it.

The **Recipe Books** tab shows where each book comes from and what it makes. Search by book, recipe, ingredient, product or town.

The **Personal** tab shows how much you have done, with two charts: the quests you ticked as Done (Adventure, Merchant, Maritime, Dungeons, Treasure Hunt, Royal Order) and the landing points you ticked as Visited. Quests can also be searched by reward.

The **Ship Builder** tab estimates free-style shipbuilding: pick a ship, hull material and parts, and see the expected stats and their range. It also adds up Shipbuilding rank boosts and shows the skill proficiency an order gives with a charm.

The colours of the yellow direction line and the pink view line can be changed in Settings.

"Follow ship" keeps your ship in the middle of the map; dragging the map or showing a pin pauses it until you press r or f. "Show travel trail" hides or shows the blue line of where you have been. Both are in Settings.

## Updates

When the app opens it asks GitHub whether there is a newer release (GitHub sees your internet address; nothing about you or your game is sent). Nothing is downloaded until you press "Update now"; the download is checked against the release before it replaces the app. Turn the check off in Settings.

## Running

Needs Python 3.9 or newer.

Windows:

    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt

Linux:

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

Linux also needs `xdotool` and an X11 session, or XWayland with the game running under it (e.g. `sudo apt install xdotool`). If Qt says it cannot load the "xcb" platform plugin, install `libxcb-cursor0`. Under Wayland the screen grab can come back black; an X11 (Xorg) session is the safe choice. The coordinate strip must not be covered by another window.

Quest data is included in `data/quests.db`. To rebuild it, download `quests.csv` and `towns.csv` from gvdb.mydns.jp, put them in `data/raw/` (`discovery_items.csv` is optional; names stay in Japanese without your own `data/translations.json`), then run:

    python build_db.py

The aide list is included in `data/aides.json`. To use your own, put `aides.xlsx` in `data/raw/` (the sheet layout it must follow is in `build_aides.py`), then run `python build_aides.py`.

Landing points are included in `data/land.json`. To rebuild them, put the wiki region tables in `data/raw/land_tables.json`, then run `python build_land.py`. Text is from the [Uncharted Waters Wiki](https://unchartedwaters.fandom.com/wiki/Land_Areas), CC-BY-SA. To see a point's map, save the picture from its wiki page into `data/land_maps/`, named after the page (for example `British Isles South Coast.png`).

Start the app:

    python app.py

Done ticks are saved to `quests_done.json`, window size and position to `UWOCompass.state`.

Run the tests with `python -m unittest discover tests`.

## Credits

- UWONavi by Lokkedian (https://github.com/Lokkedian/UWONavi), GPL-3.0. UWOCompass is a modified version of it (changed in 2026) and is GPL-3.0 too; see LICENSE.
- Quest and town data in `data/quests.db` from [gvdb.mydns.jp](https://gvdb.mydns.jp/db/module/Default/action/DefaultIndex), translated from Japanese.
- Aide list in `data/aides.json` from a community spreadsheet.
- The quest and aide data belong to their authors and are not covered by the GPL. If you are an author and want yours removed or credited differently, open an issue.
- Landing point text in `data/land.json` from the [Uncharted Waters Wiki](https://unchartedwaters.fandom.com/wiki/Land_Areas), [CC-BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/), reformatted into JSON; that file stays under the same licence.
- Uncharted Waters Online belongs to its owners; this is an unofficial fan tool.

## Updating the data

| What | How |
| --- | --- |
| Ship list, ship builder, recipe books | `python update_data.py` |
| Quests | `python build_db.py` |
| Landing points | `python build_land.py` |
| Aides | `python build_aides.py` |
| Rank boosts and charms | edit `BOOSTS` and `CHARMS` in `ship_calc.py` |

Then run the tests, raise `VERSION` in `app.py` and publish a release; players get it through **Update now**. To try new data without rebuilding, put the file in a `data` folder next to the app. Players can fetch a newer ship list themselves with **Check for ship updates**.
