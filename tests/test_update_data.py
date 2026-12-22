import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import update_data

CALC = {"stats": ["Durability"], "classes": {"40": {"nome": "Small", "lim": [1]}},
        "materiais": [{"nome": "Cedar", "v": 1, "h": 1, "d": 1}],
        "navios": [{"nome": "Barca", "prof": "40", "base": [1]}],
        "partes": [{"nome": "Sail", "slot": "sail", "tam": [], "st": {}, "mat": False}]}
SITE = {"fs_calc": CALC, "itens": [], "cidades": [],
        "livros": [["b", "Baking", None]], "receitas": []}
PAGE = ("<script>const EMB=" + json.dumps(SITE) + ";</script>").encode()
SHIPS = {"columns": ["#", "Ship Name"], "rows": [["1", "Barca"]], "updated": "2026-01-01"}


class UpdateDataTest(unittest.TestCase):
    def run_update(self, folder, page):
        with mock.patch("update_data._open", return_value=io.BytesIO(page)), \
                mock.patch("ship_list.fetch", return_value=dict(SHIPS)), mock.patch("builtins.print"):
            update_data.main(Path(folder))

    def test_writes_every_file(self):
        with tempfile.TemporaryDirectory() as folder:
            self.run_update(folder, PAGE)
            for name in ("shipbuild.json", "recipes.json", "ships.json", "raw/solardb.html"):
                self.assertTrue((Path(folder) / name).exists(), name)

    def test_a_broken_or_shrunken_source_changes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            kept = json.dumps({"books": [{"recipes": []}] * 50})
            (Path(folder) / "recipes.json").write_text(kept)
            for page in (b"<html>moved</html>", PAGE):
                with self.assertRaises(SystemExit):
                    self.run_update(folder, page)
                self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), ["recipes.json"])
            self.assertEqual((Path(folder) / "recipes.json").read_text(), kept)


if __name__ == "__main__":
    unittest.main()
