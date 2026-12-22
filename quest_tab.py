"""Quest browser tab. All quest data is untrusted, so it is only ever shown as plain text."""
import json
import os
import sqlite3

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QLabel, QLineEdit, QListView,
                               QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget, QStackedWidget)

import questdb
from flow import Splitter
import route


HELP = """How to use Quests

• Search by quest or discovery name (Ctrl+F), by reward, or filter by type, city and skill.
• Click a quest to see its details, quest chain, prerequisites and what it unlocks.
• "Follow route on map" walks you through its steps: use Back and Next on the Map tab.
• Double-click a route step to start from there. "Landing point" opens a stop's details,
  and "Stop route" ends the route.
• "Show ... on map" marks a city where the quest starts.
• Tick "Done" to keep track of finished quests."""


SOURCE_URL = "https://gvdb.mydns.jp/db/module/Default/action/DefaultIndex"
DISCLAIMER = ('Quest details are translated from the Japanese site '
              '<a href="%s">大航海時代DB (gvdb.mydns.jp)</a> and may not be correct. '
              'Check the original if something looks wrong.') % SOURCE_URL


def _chain_name(row):
    return row["series_en"] or row["series_ja"]


def _count(n):
    return "%d quest%s" % (n, "" if n == 1 else "s")


def _line(row):
    parts = [_name(row), row["cities"], row["skills"]]
    return " — ".join(p for p in parts if p)


def _name(row):
    return row["name_en"] or row["name_ja"] or "(no name)"


class QuestModel(QAbstractListModel):
    def __init__(self, done, parent=None):
        super().__init__(parent)
        self.rows = []
        self.done = done

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        done = row["id"] in self.done
        if role == Qt.DisplayRole:
            return ("✓ " if done else "") + _name(row)
        if role == Qt.AccessibleTextRole:
            return _name(row) + (", done" if done else "")
        return None

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()


class QuestTab(QWidget):
    pinRequested = Signal(str, float, float)

    routeRequested = Signal(str, list, int)  # quest name, stops, index to start at
    doneChanged = Signal()

    def __init__(self, db_path, state_path, land=(), parent=None):
        super().__init__(parent)
        self.state_path = state_path
        self.conn = None
        self.quest = None
        self._ticked = False
        layout = QVBoxLayout(self)
        try:
            if not os.path.isfile(db_path):  # sqlite would create an empty file
                raise OSError("file not found")
            self.conn = questdb.connect(db_path)
            offers, cities, skills = questdb.filters(self.conn)
            rows = questdb.search(self.conn)
        except (OSError, sqlite3.Error) as error:
            message = QLabel("Quest database could not be opened:\n%s\n%s\n\n"
                             "Put quests.db in a data folder next to UWOCompass (from source: run python build_db.py), then restart." % (db_path, error))
            message.setTextFormat(Qt.PlainText)
            message.setWordWrap(True)
            message.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
            layout.addWidget(message, 0, Qt.AlignCenter)
            return
        self.done = self._load_done()

        # Left: search, filters, results
        left = QWidget()
        column = QVBoxLayout(left)
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Search quests (Ctrl+F)")
        self.search_box.setAccessibleName("Search quests")
        self.search_box.setClearButtonEnabled(True)
        column.addWidget(self.search_box)
        self.reward_box = QLineEdit()
        self.reward_box.setPlaceholderText("Search rewards (e.g. crystal)")
        self.reward_box.setAccessibleName("Search rewards")
        self.reward_box.setClearButtonEnabled(True)
        column.addWidget(self.reward_box)
        self.type_box = self._combo(column, "All types", offers, "Filter by type")
        self.city_box = self._combo(column, "All cities", cities, "Filter by city")
        self.skill_box = self._combo(column, "All skills", skills, "Filter by skill")
        self.count_label = QLabel()
        column.addWidget(self.count_label)
        self.model = QuestModel(self.done, self)
        self.results = QListView()
        self.results.setUniformItemSizes(True)  # keeps thousands of rows fast
        self.results.setModel(self.model)
        self.results.setAccessibleName("Quest results")
        column.addWidget(self.results)

        # Right: detail
        detail = QWidget()
        column = QVBoxLayout(detail)
        self.title_label = self._label(column)
        font = QFont(self.title_label.font())
        font.setPointSizeF(font.pointSizeF() * 1.4)
        font.setBold(True)
        self.title_label.setFont(font)
        self.done_box = QCheckBox("&Done")
        column.addWidget(self.done_box)
        self.info_label = self._label(column)
        self.pin_layout = QVBoxLayout()
        column.addLayout(self.pin_layout)
        self.stops = []
        self.route_header = QLabel("Route (double-click a step to follow it from there)")
        column.addWidget(self.route_header)
        self.route_list = QListWidget()
        self.route_list.setAccessibleName("Route")
        self.route_list.setWordWrap(True)
        self.route_list.setFixedHeight(150)  # steps wrap; longer routes scroll
        self.route_list.itemActivated.connect(lambda item: self.follow(self.route_list.row(item)))
        column.addWidget(self.route_list)
        self.route_button = QPushButton("Follow route on map")
        self.route_button.clicked.connect(lambda: self.follow(max(self.route_list.currentRow(), 0)))
        column.addWidget(self.route_button, 0, Qt.AlignLeft)
        self.chain_header, self.chain_list = self._quest_list(column, "Quest chain")
        self.required_header, self.required_list = self._quest_list(column, "Needed for")
        self.prereq_header, self.prereq_list = self._quest_list(column, "Prerequisites")
        self.followup_header, self.followup_list = self._quest_list(column, "Unlocks")
        self.notes_header = QLabel("Notes")
        column.addWidget(self.notes_header)
        self.original_box = QCheckBox("Show original &Japanese")
        column.addWidget(self.original_box)
        self.notes = QPlainTextEdit()
        self.notes.setReadOnly(True)
        self.notes.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.notes.setTabChangesFocus(True)
        self.notes.setAccessibleName("Quest notes")
        self.notes.setMinimumHeight(220)
        column.addWidget(self.notes, 1)
        self.detail = QScrollArea()
        self.detail.setWidgetResizable(True)
        self.detail.setWidget(detail)

        splitter = Splitter()
        splitter.addWidget(left)
        self.help_label = QLabel(HELP)
        self.help_label.setWordWrap(True)
        self.help_label.setAlignment(Qt.AlignTop)
        self.help_label.setMargin(12)
        self.right = QStackedWidget()  # help until a quest is picked
        self.right.addWidget(self.help_label)
        self.right.addWidget(self.detail)
        splitter.addWidget(self.right)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([320, 700])
        layout.addWidget(splitter, 1)
        self.disclaimer = QLabel(DISCLAIMER)
        self.disclaimer.setWordWrap(True)
        self.disclaimer.setOpenExternalLinks(True)
        self.disclaimer.setTextInteractionFlags(Qt.TextBrowserInteraction)
        layout.addWidget(self.disclaimer)

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.refresh)
        self.search_box.textChanged.connect(lambda _: self.timer.start())
        self.reward_box.textChanged.connect(lambda _: self.timer.start())
        for box in (self.type_box, self.city_box, self.skill_box):
            box.currentIndexChanged.connect(lambda _: self.refresh())
        self.results.selectionModel().currentChanged.connect(self._result_changed)
        self.done_box.toggled.connect(lambda on: self.quest and self.set_done(self.quest["id"], on))
        self.original_box.toggled.connect(lambda _: self._show_notes())
        shortcut = QShortcut(QKeySequence.Find, self, self.search_box.setFocus)
        shortcut.setContext(Qt.WidgetWithChildrenShortcut)

        self.places = route.Places(questdb.towns(self.conn), land)
        self._set_rows(rows)
        self.show_quest(None)

    # -- building blocks

    @staticmethod
    def _combo(layout, everything, values, name):
        box = QComboBox()
        box.addItem(everything, None)
        for value in values:
            box.addItem(value, value)
        box.setAccessibleName(name)
        layout.addWidget(box)
        return box

    @staticmethod
    def _label(layout):
        label = QLabel()
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        layout.addWidget(label)
        return label

    def _quest_list(self, layout, title):
        header = QLabel(title)
        widget = QListWidget()
        widget.setAccessibleName(title)
        header.setBuddy(widget)
        layout.addWidget(header)
        layout.addWidget(widget)
        widget.itemChanged.connect(self._item_ticked)
        widget.itemClicked.connect(self._open_item)
        widget.itemActivated.connect(self._open_item)
        return header, widget

    # -- done ticks

    def _load_done(self):
        try:
            with open(self.state_path, encoding="utf-8") as handle:
                return {int(i) for i in json.load(handle)["done"]}
        except FileNotFoundError:
            return set()
        except (OSError, ValueError, KeyError, TypeError):
            try:  # keep the unreadable file rather than overwrite it on the next tick
                os.replace(self.state_path, self.state_path + ".bad")
            except OSError:
                pass
            return set()

    def set_done(self, quest_id, on):
        if (quest_id in self.done) == on:
            return
        (self.done.add if on else self.done.discard)(quest_id)
        try:
            with open(self.state_path + ".tmp", "w", encoding="utf-8") as handle:
                json.dump({"done": sorted(self.done)}, handle)
            os.replace(self.state_path + ".tmp", self.state_path)
        except OSError as error:
            self.count_label.setText("Could not save done ticks: %s" % error.strerror)
        self.results.viewport().update()
        self._update_ticks()
        self.doneChanged.emit()

    def _item_ticked(self, item):
        # The same mouse release may also report a click; that click must not open the quest.
        self._ticked = True
        QTimer.singleShot(0, self, lambda: setattr(self, "_ticked", False))
        self.set_done(item.data(Qt.UserRole), item.checkState() == Qt.Checked)

    # -- results

    def refresh(self):
        self.timer.stop()
        self._set_rows(questdb.search(self.conn, self.search_box.text().strip(), self.type_box.currentData(),
                                      self.city_box.currentData(), self.skill_box.currentData(),
                                      self.reward_box.text().strip()))

    def _set_rows(self, rows):
        self.model.set_rows(rows)
        self.count_label.setText("%d quests" % len(rows))
        if self.quest:
            self._select_result(self.quest["id"])

    def _result_changed(self, current, _previous):
        if current.isValid():
            self.show_quest(self.model.rows[current.row()]["id"])

    def _select_result(self, quest_id):
        """Highlight the shown quest in the results, or nothing if it is filtered out."""
        selection = self.results.selectionModel()
        selection.blockSignals(True)
        for number, row in enumerate(self.model.rows):
            if row["id"] == quest_id:
                index = self.model.index(number)
                self.results.setCurrentIndex(index)
                self.results.scrollTo(index)
                break
        else:
            selection.clear()
        selection.blockSignals(False)
        self.results.viewport().update()

    # -- detail

    def _open_item(self, item):
        if self._ticked:
            return
        # Deferred: show_quest rebuilds the list that is still handling this click.
        quest_id = item.data(Qt.UserRole)
        if quest_id is None:
            return
        QTimer.singleShot(0, self, lambda: self.show_quest(quest_id))

    def follow(self, index):
        if self.stops:
            self.routeRequested.emit(_name(self.quest), self.stops, index)

    def _show_route(self):
        self.stops = route.stops(self.quest["notes_en"], self.places) if self.quest else []
        self.route_list.clear()
        for stop in self.stops:
            where = stop["place"] or "no place recognised"
            self.route_list.addItem("{}. {}  →  {}".format(stop["step"], stop["text"], where))
        for widget in (self.route_header, self.route_list, self.route_button):
            widget.setVisible(bool(self.stops))

    def show_quest(self, quest_id):
        row = None if quest_id is None else questdb.get(self.conn, quest_id)
        self.quest = row
        self.detail.widget().setVisible(row is not None)
        self.right.setCurrentIndex(0 if row is None else 1)
        if row is None:
            return
        self._select_result(quest_id)
        self.title_label.setText(_name(row))
        self.done_box.blockSignals(True)
        self.done_box.setChecked(quest_id in self.done)
        self.done_box.blockSignals(False)

        series = row["series_en"] or row["series_ja"]
        if series and row["series_no"]:
            series = "%s (part %s)" % (series, row["series_no"])
        fields = [("Type", row["offer"]), ("Difficulty", row["difficulty"]), ("Era", row["era"]),
                  ("Starting cities", row["cities"]), ("Required skills", row["skills"]),
                  ("Category", row["category"]), ("Discovery", row["discovery_en"] or row["discovery_ja"]),
                  ("Reward", row["reward_en"] or row["reward_ja"]), ("Chain", series)]
        self.info_label.setText("\n".join("%s: %s" % (k, v) for k, v in fields if v not in (None, "")))

        while self.pin_layout.count():
            button = self.pin_layout.takeAt(0).widget()
            button.hide()
            button.deleteLater()
        previous = self.info_label  # new widgets would otherwise come last in the Tab order
        for city in filter(None, (c.strip() for c in (row["cities"] or "").split(","))):
            point = self.places.towns.get(city)
            if point:
                button = QPushButton("Show %s on map" % city.replace("&", "&&"))
                button.clicked.connect(
                    lambda _=False, c=city, p=point: self.pinRequested.emit(c, float(p[0]), float(p[1])))
                self.pin_layout.addWidget(button, 0, Qt.AlignLeft)
                QWidget.setTabOrder(previous, button)
                previous = button

        self._show_route()
        self._show_chains()
        self._fill(self.prereq_header, self.prereq_list, "Prerequisites (in order)", questdb.chain(self.conn, quest_id))
        self._fill(self.followup_header, self.followup_list, "Unlocks", questdb.followups(self.conn, quest_id))
        self._update_ticks()

        self.original_box.blockSignals(True)
        self.original_box.setChecked(False)
        self.original_box.blockSignals(False)
        self.original_box.setVisible(bool(row["notes_en"] and row["notes_ja"]))
        self._show_notes()
        self.detail.verticalScrollBar().setValue(0)

    def _show_notes(self):
        english = "" if self.original_box.isChecked() else self.quest["notes_en"]
        japanese = self.quest["notes_ja"]
        self.notes.setPlainText(english or japanese or "")
        self.notes_header.setText("Notes" if english or not japanese else "Notes (Japanese)")

    def _fill(self, header, widget, title, rows):
        def tagged(row):
            other = row["series_ja"] and row["series_ja"] != self.quest["series_ja"]  # its own is listed above
            tag = "  [%s chain]" % _chain_name(row) if other else ""
            return _line(row) + tag

        self._set_items(header, widget, title, [(row["id"], tagged(row)) for row in rows])

    def _show_chains(self):
        """The chain this quest belongs to, and the other chains that wait for it."""
        def parts(rows):
            return [(r["id"], "%s%s" % ("%d. " % r["series_no"] if r["series_no"] else "", _line(r)))
                    for r in rows]

        own = questdb.series(self.conn, self.quest["series_ja"])
        title = ""
        if own:
            number, numbers = self.quest["series_no"], [r["series_no"] for r in own]
            where = ("part %d of %d" % (number, len(own)) if numbers == list(range(1, len(own) + 1))
                     else _count(len(own)))
            title = "Part of the %s chain (%s)" % (_chain_name(self.quest), where)
        self._set_items(self.chain_header, self.chain_list, title or "Quest chain", parts(own))

        needing = []
        for rows in questdb.series_needing(self.conn, self.quest["id"]):
            needing.append((None, "%s chain (%s)" % (_chain_name(rows[0]), _count(len(rows)))))
            needing += parts(rows)
        self._set_items(self.required_header, self.required_list,
                        "Not in these chains, but a quest in each builds on this one", needing)
        # no "none" line for these two: most quests have no chain at all
        self.chain_header.setVisible(bool(own))
        self.required_header.setVisible(bool(needing))

    def _set_items(self, header, widget, title, entries):
        """entries: (quest id, text) for a quest with a tick box; (None, text) for a sub-heading."""
        widget.blockSignals(True)
        widget.clear()
        for quest_id, text in entries:
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, quest_id)
            item.setData(Qt.UserRole + 1, text)
            if quest_id is not None:
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Unchecked)
            widget.addItem(item)
        widget.blockSignals(False)
        header.setText(title if entries else title + ": none")
        header.setVisible(True)
        widget.setVisible(bool(entries))

    def _update_ticks(self):
        """Sync ticks, numbering and the bold "Next" marker without rebuilding the lists."""
        for widget in (self.chain_list, self.required_list, self.prereq_list, self.followup_list):
            ordered = widget is self.prereq_list
            next_found = False
            widget.blockSignals(True)
            for number in range(widget.count()):
                item = widget.item(number)
                if item.data(Qt.UserRole) is None:  # a sub-heading
                    continue
                done = item.data(Qt.UserRole) in self.done
                is_next = ordered and not done and not next_found
                next_found = next_found or is_next
                text = item.data(Qt.UserRole + 1)
                if ordered:
                    text = "%d. %s%s" % (number + 1, "Next: " if is_next else "", text)
                current = widget is self.chain_list and self.quest and item.data(Qt.UserRole) == self.quest["id"]
                item.setText(text + ("  ← this quest" if current else ""))
                font = QFont(widget.font())
                font.setBold(bool(is_next or current))
                item.setFont(font)
                item.setCheckState(Qt.Checked if done else Qt.Unchecked)
            widget.blockSignals(False)
            if widget.count():  # show up to 8 rows, then scroll
                # summed: a sub-heading row has no tick box, so it is shorter than a quest row
                widget.setFixedHeight(sum(widget.sizeHintForRow(n) for n in range(min(widget.count(), 8)))
                                      + 2 * widget.frameWidth() + widget.horizontalScrollBar().sizeHint().height())
        if self.quest:
            self.done_box.blockSignals(True)
            self.done_box.setChecked(self.quest["id"] in self.done)
            self.done_box.blockSignals(False)
