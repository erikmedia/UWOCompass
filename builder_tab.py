"""Ship Builder tab: free-style shipbuilding estimate from data/shipbuild.json."""
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QCompleter, QFormLayout, QGroupBox,
                               QHeaderView, QLabel, QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

import ship_calc

COLUMNS = ["Stat", "Base", "Parts add", "Limit", "Expected", "Range"]
NOTE = "An estimate, not checked against the game: results can differ by ±1 and each part's gain is random."


def describe(stats, names):
    return ", ".join("{} {:+d} to {:+d}".format(names[int(k)], low, high) for k, (low, high) in stats.items())


def check(data):
    """Raise if any entry would break the tab later (a file beside the app may be edited or partial)."""
    if not data["ships"]:
        raise ValueError("no ships")
    parts = {}
    for part in data["parts"]:
        part["name"], part["slot"], "L" in part["sizes"]
        describe(part["stats"], data["stats"])
        parts[len(parts)] = part
    materials = [None] + data["materials"]
    for material in materials[1:]:
        "{name}{vsail}{hsail}{durability}".format(**material)
    for ship in data["ships"]:
        ship["name"] + ""
        for material in materials if ship is data["ships"][0] else [None]:
            for row in ship_calc.calculate(ship, data["classes"][ship["class"]]["limit"], parts, material):
                data["stats"][row[0]]


class BuilderTab(QScrollArea):
    def __init__(self, json_path):
        super().__init__()
        self.setWidgetResizable(True)
        page = QWidget()
        self.setWidget(page)
        column = QVBoxLayout(page)
        try:
            data = json.loads(Path(json_path).read_text(encoding="utf-8"))
            self.stats, self.classes = data["stats"], data["classes"]
            self.ships, self.parts, self.materials = data["ships"], data["parts"], data["materials"]
            check(data)
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, ZeroDivisionError):
            message = QLabel("No shipbuilding data. Put shipbuild.json in a data folder next to UWOCompass "
                             "(from source: run python build_shipbuild.py).")
            message.setWordWrap(True)
            column.addWidget(message, 0, Qt.AlignCenter)
            return

        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.mode = QComboBox()
        self.mode.addItems(["New build", "Upgrade"])
        self.ship = self._combo([s["name"] for s in self.ships])
        self.ship.setEditable(True)  # type any part of the name
        self.ship.setInsertPolicy(QComboBox.NoInsert)
        self.ship.completer().setCompletionMode(QCompleter.PopupCompletion)
        self.ship.completer().setFilterMode(Qt.MatchContains)
        # text that names no ship must not stay above another ship's numbers
        self.ship.lineEdit().editingFinished.connect(
            lambda: self.ship.setEditText(self.ship.itemText(self.ship.currentIndex())))
        self.material = self._combo(["No change"] + [
            "{} (sails {}%, durability {}%)".format(m["name"], m["vsail"], m["durability"])
            for m in self.materials])
        self.proficiency = QSpinBox()
        self.proficiency.setToolTip("The ship's sailing proficiency. Below the maximum, parts can add less.")
        self.excess = QSpinBox()
        self.excess.setRange(0, 100)
        self.excess.setSuffix("%")
        self.excess.setToolTip("Load can change freely by (Shipbuilding rank + 5)%. "
                               "Each 1% beyond that costs sail, rowing and wave resistance.")
        form.addRow("Build type", self.mode)
        form.addRow("Ship", self.ship)
        form.addRow("Hull material", self.material)
        form.addRow("Sailing proficiency", self.proficiency)
        form.addRow("Load change beyond limit", self.excess)
        self.slots = []
        for label, _slot, _needed in ship_calc.SLOTS:
            box = self._combo([])
            self.slots.append(box)
            form.addRow(label, box)
        column.addLayout(form)

        self.warning = QLabel()
        self.warning.setWordWrap(True)
        column.addWidget(self.warning)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setAccessibleName("Estimated ship stats")
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(340)
        column.addWidget(self.table)

        group = QGroupBox("Shipbuilding rank boosts")
        boosts = QVBoxLayout(group)
        rank_form = QFormLayout()
        self.rank = QSpinBox()
        self.rank.setRange(1, ship_calc.RANK_CAP)
        rank_form.addRow("Your Shipbuilding rank", self.rank)
        boosts.addLayout(rank_form)
        self.boosts = {}
        for name, value, equipment in ship_calc.BOOSTS:
            box = QCheckBox("{} (+{}{})".format(name, value, ", equipment" if equipment else ""))
            box.toggled.connect(lambda _: self.update_rank())
            boosts.addWidget(box)
            self.boosts[name] = box
        self.rank_label = QLabel()
        self.rank_label.setWordWrap(True)
        boosts.addWidget(self.rank_label)
        column.addWidget(group)

        group = QGroupBox("Shipbuilding proficiency (skill experience)")
        gain = QFormLayout(group)
        gain.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.charm = self._combo(["None"] + ["{} (+{}%, 1 hour)".format(*c) for c in ship_calc.CHARMS])
        self.days = QSpinBox()
        self.days.setRange(1, 365)
        gain.addRow("Charm", self.charm)
        gain.addRow("Build days of the order", self.days)
        self.gain_label = QLabel()
        self.gain_label.setWordWrap(True)
        gain.addRow(self.gain_label)
        column.addWidget(group)

        note = QLabel(NOTE)
        note.setWordWrap(True)
        column.addWidget(note)

        self.ship.currentIndexChanged.connect(lambda _: self.ship_changed())
        self.mode.currentIndexChanged.connect(lambda _: self.update_table())
        for box in [self.material] + self.slots:
            box.currentIndexChanged.connect(lambda _: self.update_table())
        self.proficiency.valueChanged.connect(lambda _: self.update_table())
        self.excess.valueChanged.connect(lambda _: self.update_table())
        self.rank.valueChanged.connect(lambda _: self.update_rank())
        self.charm.currentIndexChanged.connect(lambda _: self.update_rank())
        self.days.valueChanged.connect(lambda _: self.update_rank())
        self.ship_changed()
        self.update_rank()

    @staticmethod
    def _combo(items):
        box = QComboBox()
        box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        box.setMinimumContentsLength(24)  # long part names must not widen the window
        box.addItems(items)
        return box

    def ship_changed(self):
        ship = self.ships[self.ship.currentIndex()]
        for box, (_label, slot, _needed) in zip(self.slots, ship_calc.SLOTS):
            previous = box.currentData()
            box.blockSignals(True)
            box.clear()
            box.addItem("None", None)
            for part in ship_calc.parts_for(self.parts, slot, ship["class"]):
                effect = describe(part["stats"], self.stats)
                box.addItem(part["name"] + (" ({})".format(effect) if effect else ""), part["name"])
            box.setCurrentIndex(max(0, box.findData(previous)))
            box.blockSignals(False)
        maximum = int(ship["class"])
        self.proficiency.blockSignals(True)
        self.proficiency.setRange(0, maximum)
        self.proficiency.setValue(maximum)
        self.proficiency.setSuffix(" of {}".format(maximum))
        self.proficiency.blockSignals(False)
        self.update_table()

    def chosen(self):
        by_name = {p["name"]: p for p in self.parts}
        new = self.mode.currentIndex() == 0
        return {i: by_name[box.currentData()] for i, box in enumerate(self.slots)
                if box.currentData() and (new or ship_calc.SLOTS[i][1] != "hull")}

    def update_table(self):
        new = self.mode.currentIndex() == 0
        self.slots[0].setEnabled(new)  # hull and its material are only chosen for a new ship
        self.material.setEnabled(new)
        ship = self.ships[self.ship.currentIndex()]
        material = self.materials[self.material.currentIndex() - 1] if new and self.material.currentIndex() else None
        chosen = self.chosen()
        rows = ship_calc.calculate(ship, self.classes[ship["class"]]["limit"], chosen, material,
                                   self.proficiency.value(), self.excess.value())
        self.table.setRowCount(len(rows))
        for r, (stat, base, low, high, limit, expected, least, most) in enumerate(rows):
            cells = [self.stats[stat], str(base), "{:+d} to {:+d}".format(low, high) if low or high else "",
                     "+{}".format(limit), str(expected), str(least) if least == most else "{} to {}".format(least, most)]
            for c, text in enumerate(cells):
                self.table.setItem(r, c, QTableWidgetItem(text))
        self.warning.setText(ship_calc.missing(chosen, new))

    def update_rank(self):
        names = [name for name, box in self.boosts.items() if box.isChecked()]
        total, boost = ship_calc.boosted_rank(self.rank.value(), names)
        self.rank_label.setText(
            "Boosted rank: {} (+{}). Equipment adds at most +{}, everything +{}, rank stops at {}. Boosts count "
            "towards the rank a build needs; they do not change the stats above.".format(
                total, boost, ship_calc.EQUIPMENT_CAP, ship_calc.BOOST_CAP, ship_calc.RANK_CAP))
        percent = ship_calc.CHARMS[self.charm.currentIndex() - 1][1] if self.charm.currentIndex() else 0
        self.gain_label.setText(
            "Proficiency for this order: {} (your rank without boosts x days x 0.525, rounded down; "
            "charm +{}%).".format(ship_calc.proficiency_gain(self.rank.value(), self.days.value(), percent), percent))
