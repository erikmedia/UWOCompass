import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtWidgets import QApplication

import build_recipes
from recipes_tab import RecipesTab

app = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parent.parent

SITE = {"itens": [["1", "Flour"], ["2", "Bread"]], "cidades": [{"id": "c", "nome": "Lisbon"}],
        "livros": [["b", "Baking", "", "", None, None, None, [], {"en": "", "cidades": ["c"], "papel": "Tool shop"}]],
        "receitas": [[1, "Loaf", "Cooking", 3, "1", "normal", "Baking", [["1", 2]], ["2"], "b"],
                     [2, "Burnt", "Cooking", 3, "1", "fail", "Baking", [], [], "b"]]}


class RecipesTest(unittest.TestCase):
    def test_convert(self):
        book = build_recipes.convert(SITE)["books"][0]
        self.assertEqual(book["where"], "Lisbon - Tool shop")
        self.assertEqual(book["recipes"], [{"name": "Loaf", "rank": 3, "note": "", "needs": "Flour x2",
                                            "makes": "Bread"}])

    def test_search_finds_a_book_by_ingredient(self):
        tab = RecipesTab(ROOT / "data" / "recipes.json")
        tab.search.setText("galette")
        shown = [b["name"].lower() for r, b in enumerate(tab.books) if not tab.table.isRowHidden(r)]
        self.assertIn("renowned patissier's recipe book", shown)
        self.assertLess(len(shown), len(tab.books))
        tab.table.selectRow(next(r for r, b in enumerate(tab.books) if b["name"].lower() == shown[0]))
        self.assertGreater(tab.recipes.rowCount(), 0)

    def test_missing_data(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertFalse(hasattr(RecipesTab(Path(folder) / "recipes.json"), "table"))
            edited = Path(folder) / "edited.json"  # a hand-edited recipe without a note
            edited.write_text('{"books": [{"name": "B", "where": "", "skills": [], '
                              '"recipes": [{"name": "R", "rank": 1, "needs": "", "makes": ""}]}]}')
            tab = RecipesTab(edited)
            tab.table.selectRow(0)
            self.assertEqual(tab.recipes.rowCount(), 1)


if __name__ == "__main__":
    unittest.main()
