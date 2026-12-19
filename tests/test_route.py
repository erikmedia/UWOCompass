import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

import route  # noqa: E402
from map_tab import MapTab  # noqa: E402

TOWNS = {"Naples": (1, 1), "Beirut": (2, 2), "Seville": (3, 3), "Dublin": (4, 4)}


def point(name, page=None, reach="", at=None):
    return {"name": name, "page": page or name, "reach": reach, "at": at}


LAND = [point("North Beirut", reach="Beirut Gatekeeper"), point("North Dublin", reach="Dublin Gatekeeper"),
        point("Boyne Valley", reach="North Dublin / Large Tree"),
        point("South-South-West Africa Landing", "Africa Southwest Coast", at=[730, 5778])]


class RouteTest(unittest.TestCase):
    def setUp(self):
        self.places = route.Places(TOWNS, LAND)

    def test_noble_flower(self):
        notes = "1. Naples  Tavern, Trader\n2. North of Beirut: use Ecological Research\n\n※Bonus quest: Saturday"
        stops = route.stops(notes, self.places)
        self.assertEqual([(s["step"], s["place"], s["at"], s["land"]) for s in stops],
                         [(1, "Naples", (1, 1), None), (2, "North Beirut", (2, 2), "North Beirut")])
        self.assertNotIn("Bonus", stops[1]["text"])

    def test_names(self):
        def names(text):
            return [p[0] for p in self.places.find(text)]

        self.assertEqual(names("Seville, then Naples and Seville"), ["Seville", "Naples"])
        self.assertEqual(names("Boyne Valley: use Recognition"), ["Boyne Valley"])
        self.assertEqual(self.places.find("Boyne Valley")[0][1], (4, 4))  # via North Dublin's gate
        self.assertEqual(names("South-southwest coast of Africa: a cactus"), ["South-South-West Africa Landing"])
        self.assertEqual(names("Neapolitan food"), [])

    def test_notes_spellings(self):
        land = [point("Northwest coast of Australia", at=[5, 5]), point("Persian Gulf North Shore Landing",
                "Persian Gulf North Coast", at=[6, 6]), point("Africa North Coast", at=[7, 7])]
        places = route.Places(dict(TOWNS, Pegu=(8, 8)), land + [point("North of Pegu", reach="Pegu ??")])

        def names(text):
            return [p[0] for p in places.find(text)]

        self.assertEqual(names("Northwest Coast of Australia: search"), ["Northwest coast of Australia"])
        self.assertEqual(names("North coast of the Persian Gulf"), ["Persian Gulf North Shore Landing"])
        self.assertEqual(names("North coast of Africa Near the rock"), ["Africa North Coast"])
        self.assertEqual(names("North of Pegu: search"), ["Pegu"])
        self.assertEqual(names('From Naples, defeat the "Dublin Pirate Raiders"'), ["Naples"])

    def test_numbering_slips(self):
        self.assertEqual(route.parse_steps("1.A\n2.B\n4.C\n4.D\n5,E"), ["A", "B", "C", "D", "E"])
        self.assertEqual(route.parse_steps("1.A\n2.B\n3.C\n1.other"), ["A", "B", "C"])

    def test_ditto_stays_at_the_last_place(self):
        stops = route.stops("1. Seville, then Naples Archive\n2.〃 Tavern Master\n3.〃 Trader\n4. Somewhere\n5.〃 Clerk",
                            self.places)
        self.assertEqual([s["place"] for s in stops], ["Seville", "Naples", "Naples", "Naples", None, None])

    def test_steps(self):
        self.assertEqual(route.parse_steps("Type: Delivery\nDeliver to: Barcelona Town Official"),
                         ["Barcelona Town Official"])
        self.assertEqual(route.parse_steps("1.A\n more\n2) B\n\n1. other list"), ["A more", "B"])
        self.assertEqual(route.parse_steps(None), [])
        self.assertEqual(route.stops("1. Somewhere unknown", self.places)[0]["place"], None)

    def test_stop_route_keeps_other_pin(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            tab = MapTab(folder, game=mock.Mock(**{"backend.problem.return_value": None}))
            stop = {"step": 1, "text": "Naples", "place": "Naples", "at": (1, 1), "land": None}
            tab.start_route("q", [stop])
            tab.set_pin("Beirut", 2, 2)  # "Show on map" elsewhere
            tab.stop_route()
            self.assertEqual(tab.map.pin, ("Beirut", 2, 2))
            tab.start_route("q", [stop])
            tab.stop_route()
            self.assertIsNone(tab.map.pin)


if __name__ == "__main__":
    unittest.main()
