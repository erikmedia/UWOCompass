"""Recipe Books tab: where each book comes from and what it makes, from data/recipes.json."""
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QTableWidgetItem, QVBoxLayout, QWidget

from aides_tab import make_table
from flow import FlowLayout, Splitter

RECIPE_COLUMNS = ["Recipe", "Rank", "Ingredients", "Makes", "Note"]


def ranks(book):
    found = sorted({r["rank"] for r in book["recipes"] if r["rank"]})
    if not found:
        return ""
    return str(found[0]) if len(found) == 1 else "{}-{}".format(found[0], found[-1])


def text_of(recipe):
    return " ".join([recipe["name"], recipe["needs"], recipe["makes"]]).casefold()


class RecipesTab(QWidget):
    def __init__(self, json_path):
        super().__init__()
        layout = QVBoxLayout(self)
        try:
            self.books = json.loads(Path(json_path).read_text(encoding="utf-8"))["books"]
            self.haystacks = [" ".join([b["name"], b["where"]] + [text_of(r) for r in b["recipes"]]).casefold()
                              for b in self.books]
            rows = [{"Book": b["name"], "Skill": ", ".join(b["skills"]), "Rank": ranks(b), "Where": b["where"]}
                    for b in self.books]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            message = QLabel("No recipe books. Put recipes.json in a data folder next to UWOCompass "
                             "(from source: run python build_recipes.py).")
            message.setAlignment(Qt.AlignCenter)
            message.setWordWrap(True)
            layout.addWidget(message)
            return

        bar = FlowLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search book, recipe, ingredient, product or town")
        self.search.setAccessibleName("Search recipe books")
        self.search.setMinimumWidth(280)
        self.search.textChanged.connect(lambda _: self.apply_filters())
        bar.addWidget(self.search)
        self.skill = QComboBox()
        self.skill.setAccessibleName("Skill")
        self.skill.addItem("All skills", None)
        for skill in sorted({s for b in self.books for s in b["skills"]}):
            self.skill.addItem(skill, skill)
        self.skill.currentIndexChanged.connect(lambda _: self.apply_filters())
        bar.addWidget(self.skill)
        self.count = QLabel()
        bar.addWidget(self.count)
        layout.addLayout(bar)

        self.table = make_table(["Book", "Skill", "Rank", "Where"], rows, "Recipe books")
        self.table.itemSelectionChanged.connect(self.show_selected)
        side = QWidget()
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel()
        self.title.setTextFormat(Qt.PlainText)  # the data is never rendered as HTML
        self.title.setWordWrap(True)
        self.title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        column.addWidget(self.title)
        self.recipes = make_table(RECIPE_COLUMNS, [], "Recipes in this book")
        column.addWidget(self.recipes, 1)
        splitter = Splitter()
        splitter.addWidget(self.table)
        splitter.addWidget(side)
        splitter.setSizes([500, 550])
        layout.addWidget(splitter, 1)
        self.show_selected()
        self.apply_filters()

    def show_selected(self):
        selected = self.table.selectionModel().selectedRows()
        book = self.books[selected[0].row()] if selected else None
        recipes = book["recipes"] if book else []
        self.title.setText("\n".join(p for p in (book["name"], book["where"]) if p) if book
                           else "Select a book to see its recipes.")
        words = self.search.text().casefold().split()
        bold = QFont(self.recipes.font())
        bold.setBold(True)
        self.recipes.setRowCount(0)
        self.recipes.setRowCount(len(recipes))
        for r, recipe in enumerate(recipes):
            cells = [recipe["name"], str(recipe["rank"] or ""), recipe["needs"], recipe["makes"], recipe.get("note", "")]
            matches = words and all(w in text_of(recipe) for w in words)
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if matches:
                    item.setFont(bold)  # the recipe the search found
                self.recipes.setItem(r, c, item)

    def apply_filters(self):
        words = self.search.text().casefold().split()
        shown = 0
        for r, book in enumerate(self.books):
            keep = self.skill.currentData() in (None, *book["skills"]) and all(w in self.haystacks[r] for w in words)
            self.table.setRowHidden(r, not keep)
            shown += keep
        self.count.setText("{} of {}".format(shown, len(self.books)))
        selected = self.table.selectionModel().selectedRows()
        if selected and self.table.isRowHidden(selected[0].row()):
            self.table.clearSelection()
        else:
            self.show_selected()  # the bold rows follow the search
