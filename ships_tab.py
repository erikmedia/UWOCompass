"""Ship List tab: every ship and its stats, with a button to fetch the newest list."""
import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHeaderView, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import ship_list
from flow import FlowLayout

NOTE = "Lists the Maris server. Ventus may differ."
FILTERS = (("Size", "All sizes"), ("Type", "All types"), ("Cash Ship", "Cash and other ships"))


class ShipsTab(QWidget):
    _fetched = Signal(object)  # the new list, or an Exception

    def __init__(self, packed, saved):
        super().__init__()
        self.saved = saved
        self.data = ship_list.load(packed, saved)
        layout = QVBoxLayout(self)
        bar = FlowLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search ship name or material")
        self.search.setAccessibleName("Search ships")
        self.search.textChanged.connect(lambda _: self.apply_filters())
        bar.addWidget(self.search)
        self.filters = {}
        for column, everything in FILTERS:
            box = QComboBox()
            box.setAccessibleName(column)
            box.currentIndexChanged.connect(lambda _: self.apply_filters())
            bar.addWidget(box)
            self.filters[column] = (box, everything)
        self.button = QPushButton("Check for ship updates")
        self.button.clicked.connect(self.check)
        bar.addWidget(self.button)
        self.count = QLabel()
        bar.addWidget(self.count)
        layout.addLayout(bar)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.table = QTableWidget()
        self.table.setAccessibleName("Ships")
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        layout.addWidget(self.table, 1)
        note = QLabel(NOTE)
        note.setWordWrap(True)
        layout.addWidget(note)
        self._fetched.connect(self.fetched)
        self.show_list()
        self.say("")

    def say(self, message):
        updated = "List updated {}.".format(self.data["updated"]) if self.data else \
            "No ship list yet: press Check for ship updates."
        self.status.setText("{} {}".format(updated, message).strip())

    def show_list(self):
        columns, rows = (self.data["columns"], self.data["rows"]) if self.data else ([], [])
        self.table.setSortingEnabled(False)
        self.table.clear()
        self.table.setColumnCount(len(columns))
        self.table.setRowCount(len(rows))
        self.table.setHorizontalHeaderLabels(columns)
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                item = QTableWidgetItem()
                item.setData(Qt.DisplayRole, int(text) if text.isdecimal() else text)  # numbers sort as numbers
                self.table.setItem(r, c, item)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.resizeColumnsToContents()
        self.table.setSortingEnabled(True)
        self.table.sortItems(0, Qt.AscendingOrder)
        for column, (box, everything) in self.filters.items():
            previous = box.currentData()
            box.blockSignals(True)
            box.clear()
            box.addItem(everything, None)
            if column in columns:
                at = columns.index(column)
                for value in sorted({r[at] for r in rows if r[at]}):
                    box.addItem("{}: {}".format(column, value), value)
            box.setCurrentIndex(max(0, box.findData(previous)))
            box.blockSignals(False)
        self.apply_filters()

    def apply_filters(self):
        columns = self.data["columns"] if self.data else []
        words = self.search.text().casefold().split()
        wanted = [(columns.index(c), box.currentData()) for c, (box, _) in self.filters.items()
                  if box.currentData() is not None and c in columns]
        searched = [columns.index(c) for c in ("Ship Name", "Material") if c in columns]
        shown = 0
        for r in range(self.table.rowCount()):
            text = " ".join(self.table.item(r, c).text() for c in searched).casefold()
            keep = all(w in text for w in words) and all(self.table.item(r, c).text() == v for c, v in wanted)
            self.table.setRowHidden(r, not keep)
            shown += keep
        self.count.setText("{} of {}".format(shown, self.table.rowCount()))

    def check(self):
        self.button.setEnabled(False)
        self.say("Checking…")
        current = self.data

        def work():
            try:
                result = ship_list.fetch(current)
            except Exception as error:  # no network, moved sheet, bad file: keep what we have
                result = error
            try:
                self._fetched.emit(result)
            except RuntimeError:  # the app closed while we were downloading
                pass
        threading.Thread(target=work, daemon=True).start()

    def fetched(self, result):
        self.button.setEnabled(True)
        if isinstance(result, Exception):
            self.say("Couldn't check, kept your current list ({}).".format(result))
            return
        added, changed = ship_list.changes(self.data, result) if self.data else (len(result["rows"]), 0)
        self.data = result
        try:
            ship_list.save(result, self.saved)
            note = ""
        except OSError as error:
            note = " Could not save it: {}.".format(error.strerror)
        self.show_list()
        self.say(("{} new ships, {} changed.".format(added, changed) if added or changed
                  else "Already up to date.") + note)
