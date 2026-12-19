"""Aides tab: the aide list from data/aides.json, with your own tiers on top."""
import json
import os
import re
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHeaderView, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

COLUMNS = ["Aide Name", "Tier", "Source", "Category", "Best Duty"]
FILTERS = ["Category", "Source", "Tier"]
TIERS = ["S-Tier", "A-Tier", "B-Tier", "Unranked"]
BOOSTS = "Skill Boosts (+1)"
PORT = "Acquisition / Hiring Port"
HELP = """How to use Aides

• Search by name, skill, port or language.
• Separate several with ; to see aides that have all of them:
  unlock; recognition; biology
• Narrow the list by category, source, tier or skill boost.
• Click a column header to sort, and again to reverse the order.
• Click an aide to see its details here. "Show ... on map" appears
  when the list names its hiring city.
• Change a tier from its dropdown. "Reset tiers" puts the original ones back."""

from flow import FlowLayout, Splitter


def make_table(columns, rows, name):
    table = QTableWidget(len(rows), len(columns))
    table.setAccessibleName(name)
    table.setHorizontalHeaderLabels(columns)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setTabKeyNavigation(False)
    table.verticalHeader().hide()
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    table.horizontalHeader().setStretchLastSection(True)
    for r, row in enumerate(rows):
        for c, column in enumerate(columns):
            table.setItem(r, c, QTableWidgetItem(row.get(column, "")))
    return table


def skill_boosts(aide):
    """Skills the sheet names with a bonus ("Unlock +1"); its "verify ..." remarks are left out."""
    text = re.sub(r"\([^()]*\)", "", aide.get(BOOSTS, ""))
    return {name.strip() for name in re.findall(r"([A-Z][A-Za-z \-/]+?) \+\d", text)}


def search_terms(text):
    """With ";" every part is one phrase ("medicine trading; unlock"), else every word counts."""
    text = text.casefold()
    parts = text.split(";") if ";" in text else text.split()
    return [" ".join(p.split()) for p in parts if p.strip()]


def details(row):
    # "Owned?" is the sheet's tracker column, not something this app tracks.
    return "\n".join(f"{key}: {value}" for key, value in row.items() if value and key != "Owned?")


class TierBox(QComboBox):
    """A combo box that the mouse wheel cannot change while you scroll the table."""

    def wheelEvent(self, event):
        event.ignore()


class AidesTab(QWidget):
    pinRequested = Signal(str, float, float)

    def __init__(self, json_path, tiers_path, towns=None):
        super().__init__()
        self.towns = towns or {}  # {city name: (x, y)}
        self.tiers_path = Path(tiers_path)
        layout = QVBoxLayout(self)
        try:
            self.aides = json.loads(Path(json_path).read_text(encoding="utf-8"))["aides"]
            if not all(isinstance(v, str) for row in self.aides for v in row.values()):
                raise ValueError("cells must be text")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            message = QLabel("No aide list. Put aides.json in a data folder next to UWOCompass (from source: put aides.xlsx in data/raw and run python build_aides.py).")
            message.setAlignment(Qt.AlignCenter)
            message.setWordWrap(True)
            layout.addWidget(message)
            return

        # your changes only: {aide name: tier}; everything else follows the aide list
        self.changed = self._load_tiers()
        self.default_tiers = [a.get("Tier", "") for a in self.aides]
        for aide in self.aides:
            aide["Tier"] = self.changed.get(aide.get("Aide Name"), aide.get("Tier", ""))
        for row, aide in enumerate(self.aides):
            aide["Tier"] = aide["Tier"] or "Unranked"
            self.default_tiers[row] = self.default_tiers[row] or "Unranked"
        self.tiers = TIERS + sorted({a["Tier"] for a in self.aides} - set(TIERS))
        self.boosts = [skill_boosts(a) for a in self.aides]

        bar = FlowLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search name, skill, port, language (use ; between several)")
        self.search.setAccessibleName("Search aides")
        self.search.textChanged.connect(self.apply_filters)
        bar.addWidget(self.search)
        self.combos = {}
        for key in FILTERS:
            values = self.tiers if key == "Tier" else sorted({a.get(key, "") for a in self.aides} - {""})
            self.combos[key] = self._filter(bar, key, f"All: {key.lower()}", values)
        self.skill = self._filter(bar, "Skill boost", "All skills", sorted(set().union(*self.boosts)))
        self.count = QLabel()
        bar.addWidget(self.count)
        self.reset_button = QPushButton("Reset tiers")
        self.reset_button.clicked.connect(self.reset_tiers)
        bar.addWidget(self.reset_button)
        layout.addLayout(bar)

        self.table = make_table(COLUMNS, [dict(a, Tier="") for a in self.aides], "Aides")
        self.tier_boxes = []
        for r, aide in enumerate(self.aides):
            box = TierBox()
            box.setFocusPolicy(Qt.StrongFocus)
            box.setAccessibleName("Tier for " + aide.get("Aide Name", ""))
            box.addItems(self.tiers)
            box.setCurrentText(aide["Tier"])
            box.activated.connect(lambda _, row=r: self.table.isRowHidden(row) or self.table.selectRow(row))
            box.currentTextChanged.connect(lambda tier, row=r: self.set_tier(row, tier))
            self.table.setCellWidget(r, COLUMNS.index("Tier"), box)
            self.tier_boxes.append(box)
        # fit the window: Tier keeps its dropdown width, the others share the rest and wrap
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionResizeMode(COLUMNS.index("Tier"), QHeaderView.Fixed)
        header.resizeSection(COLUMNS.index("Tier"), self.tier_boxes[0].sizeHint().width() + 8 if self.aides else 90)
        self.table.setWordWrap(True)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sorted_by, self.descending = None, False  # None: the list's own order
        header.setSectionsClickable(True)
        header.setHighlightSections(False)
        header.sectionClicked.connect(self.sort_by)

        self.detail = QPlainTextEdit()  # plain text: the sheet is never rendered as HTML
        self.detail.setReadOnly(True)
        self.detail.setAccessibleName("Aide details")
        self.detail.setPlaceholderText(HELP)
        self.table.itemSelectionChanged.connect(self.show_selected)
        splitter = Splitter()
        splitter.addWidget(self.table)
        side = QWidget()
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        self.pin_layout = QVBoxLayout()
        column.addLayout(self.pin_layout)
        self.pin_buttons = []
        column.addWidget(self.detail, 1)
        splitter.addWidget(side)
        splitter.setSizes([700, 350])
        layout.addWidget(splitter, 1)
        self.apply_filters()

    def _filter(self, bar, name, everything, values):
        combo = QComboBox()
        combo.setAccessibleName(name)
        combo.addItem(everything, None)
        for value in values:
            combo.addItem(value, value)
        combo.currentIndexChanged.connect(self.apply_filters)
        bar.addWidget(combo)
        return combo

    def _load_tiers(self):
        try:
            saved = json.loads(self.tiers_path.read_text(encoding="utf-8"))
            return {name: tier for name, tier in saved.items() if isinstance(tier, str) and tier}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, AttributeError):
            try:  # keep the unreadable file rather than overwrite it
                os.replace(self.tiers_path, str(self.tiers_path) + ".bad")
            except OSError:
                pass
            return {}

    def _save_tiers(self):
        try:
            temp = str(self.tiers_path) + ".tmp"
            with open(temp, "w", encoding="utf-8") as handle:
                json.dump(self.changed, handle, ensure_ascii=False)
            os.replace(temp, self.tiers_path)
        except OSError as error:
            self.count.setText("Could not save tiers: %s" % error.strerror)

    def set_tier(self, row, tier):
        aide = self.aides[row]
        aide["Tier"] = tier
        if tier == self.default_tiers[row]:
            self.changed.pop(aide.get("Aide Name"), None)
        else:
            self.changed[aide.get("Aide Name")] = tier
        self.apply_filters()  # first: it rewrites the count, where a save error is shown
        self.show_selected()
        self._save_tiers()

    def reset_tiers(self):
        for row, box in enumerate(self.tier_boxes):
            box.blockSignals(True)
            box.setCurrentText(self.default_tiers[row])
            box.blockSignals(False)
            self.aides[row]["Tier"] = self.default_tiers[row]
        self.changed = {}
        self.apply_filters()
        self.show_selected()
        self._save_tiers()

    def show_selected(self):
        selected = self.table.selectionModel().selectedRows()
        aide = self.aides[selected[0].row()] if selected else None
        self.detail.setPlainText(details(aide) if aide else "")
        for button in self.pin_buttons:
            button.hide()
            button.deleteLater()
        self.pin_buttons = []
        for city in self.cities(aide) if aide else ():
            button = QPushButton("Show %s on map" % city.replace("&", "&&"))
            button.clicked.connect(
                lambda _=False, c=city: self.pinRequested.emit(c, *map(float, self.towns[c])))
            self.pin_layout.addWidget(button, 0, Qt.AlignLeft)
            self.pin_buttons.append(button)

    def cities(self, aide):
        """The known cities the hiring port names, in the order named."""
        if not self.towns:
            return []
        names = "|".join(map(re.escape, sorted(self.towns, key=len, reverse=True)))
        return list(dict.fromkeys(re.findall(r"(?<!\w)(?:%s)(?!\w)" % names,
                                            aide.get(PORT, "").replace("St. ", "Saint "))))

    def sort_by(self, column):
        """Reorder the rows on screen only: row numbers, and all that go by them, stay put."""
        self.descending = column == self.sorted_by and not self.descending
        self.sorted_by = column
        name = COLUMNS[column]

        def key(row):
            value = self.aides[row].get(name, "")
            return self.tiers.index(value) if name == "Tier" else value.casefold()

        rows = self.table.verticalHeader()
        order = sorted(range(len(self.aides)), key=key, reverse=self.descending)
        rows.setSectionResizeMode(QHeaderView.Fixed)  # else every move re-measures all rows
        for place, row in enumerate(order):
            rows.moveSection(rows.visualIndex(row), place)
        rows.setSectionResizeMode(QHeaderView.ResizeToContents)
        for before, after in zip(order, order[1:]):  # Tab goes down the rows as shown
            QWidget.setTabOrder(self.tier_boxes[before], self.tier_boxes[after])
        header = self.table.horizontalHeader()
        header.setSortIndicatorShown(True)
        header.setSortIndicator(column, Qt.DescendingOrder if self.descending else Qt.AscendingOrder)

    def apply_filters(self):
        words = search_terms(self.search.text())
        skill = self.skill.currentData()
        shown = 0
        for r, aide in enumerate(self.aides):
            text = " ".join(v for k, v in aide.items() if k != "Owned?").casefold()
            keep = all(w in text for w in words) and (skill is None or skill in self.boosts[r]) and all(
                c.currentData() in (None, aide.get(key)) for key, c in self.combos.items())
            if not keep and self.tier_boxes[r].hasFocus():
                self.table.setFocus()  # else Qt focuses the next row's box, and the next key changes that aide
            self.table.setRowHidden(r, not keep)
            shown += keep
        self.count.setText(f"{shown} of {len(self.aides)}")
        selected = self.table.selectionModel().selectedRows()
        if selected and self.table.isRowHidden(selected[0].row()):
            self.table.clearSelection()
