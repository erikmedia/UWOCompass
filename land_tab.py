"""Land tab: landing points from data/land.json, with your saved wiki map pictures."""
import json
import os
from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from aides_tab import make_table
from build_land import LISTS

WIKI = "https://unchartedwaters.fandom.com/wiki/"
IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".webp", ".gif")

from flow import FlowLayout, Splitter


HELP = """How to use Landing Points

• Search by name, item, enemy or landmark, or choose a region.
• Click a landing point to see what is there.
• "Show on map" marks it (not every point has a position).
• "Open wiki page" opens it in your browser. To see its map here, save the picture from that page under the file name shown when you pick the point."""


def normal(name):
    return " ".join(name.replace("_", " ").casefold().split())


def find_map(folder, point):
    """The picture saved for this point, named after its wiki page or its name; or None."""
    if not folder.is_dir():
        return None
    saved = {normal(f.stem): f for f in sorted(folder.iterdir()) if f.suffix.lower() in IMAGE_TYPES}
    return next((saved[n] for n in (normal(point["page"]), normal(point["name"])) if n in saved), None)


class MapPicture(QLabel):
    """Shows a picture as large as the space allows, never enlarged."""

    def __init__(self):
        super().__init__()
        self.source = QPixmap()
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.setMinimumSize(200, 200)
        self.setAccessibleName("Landing point map")

    def show_file(self, path, hint):
        self.source = QPixmap(str(path)) if path else QPixmap()
        if self.source.isNull():  # words read from the top left, like the other tabs
            self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            self.setMargin(12)
            self.setText(hint)
        else:
            self.setAlignment(Qt.AlignCenter)
            self.setMargin(0)
            self._fit()

    def _fit(self):
        if not self.source.isNull():
            size = self.source.size().boundedTo(self.size())
            self.setPixmap(self.source.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()


class LandTab(QWidget):
    pinRequested = Signal(str, float, float)
    visitedChanged = Signal()

    def __init__(self, json_path, maps_dir, state_path=None):
        super().__init__()
        self.state_path = state_path
        self.visited = set()
        self.maps_dir = Path(maps_dir)
        self.current = None
        layout = QVBoxLayout(self)
        try:
            self.points = json.loads(Path(json_path).read_text(encoding="utf-8"))
            for p in self.points:
                " ".join([p["region"], p["area"], p["name"], p["page"], p["reach"]]
                         + [v for key in LISTS for v in p[key]])
                if p["at"]:
                    x, y = map(float, p["at"])  # exactly two numbers
        except (OSError, ValueError, KeyError, TypeError):
            self.points = []
            message = QLabel("No landing points. Put land.json in a data folder next to UWOCompass "
                             "(from source: run python build_land.py).")
            message.setAlignment(Qt.AlignCenter)
            message.setWordWrap(True)
            layout.addWidget(message)
            return

        self.visited = self._load_visited()
        bar = FlowLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search name, item, enemy, landmark")
        self.search.setAccessibleName("Search landing points")
        self.search.textChanged.connect(self.apply_filters)
        bar.addWidget(self.search)
        self.region = QComboBox()
        self.region.setAccessibleName("Region")
        self.region.addItem("All regions", None)
        for region in dict.fromkeys(p["region"] for p in self.points):
            self.region.addItem(region, region)
        self.region.currentIndexChanged.connect(self.apply_filters)
        bar.addWidget(self.region)
        self.count = QLabel()
        bar.addWidget(self.count)
        layout.addLayout(bar)

        rows = [{"Landing point": ("✓ " if p["name"] in self.visited else "") + p["name"], "Area": p["area"], "Go via": p["reach"]} for p in self.points]
        self.table = make_table(["Landing point", "Area", "Go via"], rows, "Landing points")
        self.table.itemSelectionChanged.connect(self.show_selected)

        side = QWidget()
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        info = QWidget()  # scrolls, so a short window is not forced taller
        text = QVBoxLayout(info)
        text.setContentsMargins(0, 0, 0, 0)
        self.picture = MapPicture()
        text.addWidget(self.picture, 3)
        self.detail = QLabel()
        self.detail.setTextFormat(Qt.PlainText)  # wiki text is never rendered as HTML
        self.detail.setWordWrap(True)
        self.detail.setAlignment(Qt.AlignTop)
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        text.addWidget(self.detail, 2)
        scroll = QScrollArea()
        scroll.setAccessibleName("Landing point details")
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(info)
        column.addWidget(scroll, 1)
        self.visited_box = QCheckBox("&Visited")
        self.visited_box.clicked.connect(self.set_visited)
        column.addWidget(self.visited_box)
        buttons = QHBoxLayout()
        self.pin_button = QPushButton("Show on map")
        self.pin_button.clicked.connect(self.pin)
        buttons.addWidget(self.pin_button)
        self.wiki_button = QPushButton("Open wiki page")
        self.wiki_button.clicked.connect(self.open_wiki)
        buttons.addWidget(self.wiki_button)
        buttons.addStretch()
        column.addLayout(buttons)
        credit = QLabel("Text: Uncharted Waters Wiki (Fandom), CC-BY-SA")
        column.addWidget(credit)

        splitter = Splitter()
        splitter.addWidget(self.table)
        splitter.addWidget(side)
        splitter.setSizes([600, 450])
        layout.addWidget(splitter, 1)
        self.show_selected()
        self.apply_filters()

    def show_selected(self):
        selected = self.table.selectionModel().selectedRows()
        self.current = p = self.points[selected[0].row()] if selected else None
        self.pin_button.setEnabled(bool(p and p["at"]))
        self.wiki_button.setEnabled(bool(p))
        self.visited_box.setEnabled(bool(p))
        self.visited_box.setChecked(bool(p and p["name"] in self.visited))
        if not p:
            self.picture.show_file(None, HELP)
            self.detail.setText("")
            return
        hint = "No map picture yet. Save it from the wiki page as\n{}.png\nin {}".format(p["page"], self.maps_dir)
        self.picture.show_file(find_map(self.maps_dir, p), hint)
        lines = [p["name"], "{} · {}".format(p["region"], p["area"]), "Go via: " + p["reach"]]
        labels = ["Landmarks", "Collection", "Procurement", "Search", "Enemies"]
        lines += ["{}: {}".format(label, ", ".join(p[key])) for label, key in zip(labels, LISTS) if p[key]]
        self.detail.setText("\n".join(lines))

    def _load_visited(self):
        if not self.state_path:
            return set()
        try:
            names = json.loads(Path(self.state_path).read_text(encoding="utf-8"))["visited"]
            return {n for n in names if isinstance(n, str)}
        except FileNotFoundError:
            return set()
        except (OSError, ValueError, KeyError, TypeError):
            try:  # keep the unreadable file rather than overwrite it on the next tick
                os.replace(self.state_path, str(self.state_path) + ".bad")
            except OSError:
                pass
            return set()

    def set_visited(self, on):
        if not self.current:
            return
        name = self.current["name"]
        (self.visited.add if on else self.visited.discard)(name)
        row = self.points.index(self.current)
        self.table.item(row, 0).setText(("✓ " if on else "") + name)
        if self.state_path:
            try:
                part = str(self.state_path) + ".tmp"
                Path(part).write_text(json.dumps({"visited": sorted(self.visited)}), encoding="utf-8")
                os.replace(part, self.state_path)
            except OSError as error:
                self.count.setText("Could not save: %s" % error.strerror)
        self.visitedChanged.emit()

    def select_point(self, name):
        for row, point in enumerate(self.points):
            if point["name"] == name:
                self.search.clear()
                self.region.setCurrentIndex(0)
                self.table.selectRow(row)
                return

    def pin(self):
        if self.current and self.current["at"]:
            self.pinRequested.emit(self.current["name"], *map(float, self.current["at"]))

    def open_wiki(self):
        if self.current:
            QDesktopServices.openUrl(QUrl(WIKI + quote(self.current["page"].replace(" ", "_"))))

    def apply_filters(self):
        words = self.search.text().casefold().split()
        shown = 0
        for r, p in enumerate(self.points):
            text = " ".join([p["name"], p["page"], p["area"], p["reach"]]
                            + [v for key in LISTS for v in p[key]]).casefold()
            keep = self.region.currentData() in (None, p["region"]) and all(w in text for w in words)
            self.table.setRowHidden(r, not keep)
            shown += keep
        self.count.setText("{} of {}".format(shown, len(self.points)))
        selected = self.table.selectionModel().selectedRows()
        if selected and self.table.isRowHidden(selected[0].row()):
            self.table.clearSelection()
