"""Settings tab: which map to show, your own maps, the distance counter and About."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from flow import FlowLayout

MAP_HELP = ("A new map must show the whole world with the same edges as the built-in ones, and be twice as "
            "wide as it is tall (4096 × 2048 matches). Otherwise your ship and pins land in the wrong places. "
            "Adding a file with the same name as one of yours replaces it.")

ABOUT = """<p><b>UWOCompass {version}</b><br><a href="https://github.com/{repo}">github.com/{repo}</a></p>
<p><b>Based on</b> UWONavi by Lokkedian (GPL-3.0), a re-creation of GVONavi:<br>
<a href="https://github.com/Lokkedian/UWONavi">github.com/Lokkedian/UWONavi</a></p>
<p><b>Maps and digit images</b> come from UWONavi, which does not name their original artists.
The dark map carries a "Who Sails Wins" crest.</p>
<p><b>Data:</b> quests and towns from gvdb.mydns.jp (translated), aides from a community spreadsheet,
landing points from the Uncharted Waters Wiki (CC-BY-SA).</p>
<p>Uncharted Waters Online belongs to its owners. This is an unofficial fan tool.</p>"""


def _wrapped(text):
    label = QLabel(text)
    label.setWordWrap(True)
    return label


class SettingsTab(QScrollArea):
    def __init__(self, map_tab, version, repo, updater=None):
        super().__init__()
        self.map = map_tab
        page = QWidget()
        column = QVBoxLayout(page)

        maps = QGroupBox("Map")
        box = QVBoxLayout(maps)
        self.maps = QComboBox()
        self.maps.setAccessibleName("Map")
        self.maps.activated.connect(lambda i: self._report(self.map.select_map(self.maps.itemData(i))))
        box.addWidget(self.maps, 0, Qt.AlignLeft)
        row = QHBoxLayout()
        self.add_button = QPushButton("Add map…")
        self.add_button.clicked.connect(self.choose_map)
        row.addWidget(self.add_button)
        self.remove_button = QPushButton("Remove")
        self.remove_button.setToolTip("Delete the chosen map, if you added it")
        self.remove_button.clicked.connect(self.confirm_remove)
        row.addWidget(self.remove_button)
        row.addStretch()
        box.addLayout(row)
        self.message = _wrapped("")
        self.message.setTextFormat(Qt.PlainText)  # may hold a file name
        box.addWidget(self.message)
        box.addWidget(_wrapped(MAP_HELP))
        column.addWidget(maps)

        ship = QGroupBox("Ship")
        box = QVBoxLayout(ship)
        self.follow = QCheckBox("Follow ship")
        self.follow.clicked.connect(self.map.set_follow)
        box.addWidget(self.follow)
        box.addWidget(_wrapped("Keeps your ship in the middle of the map (hotkey f). Dragging the map or "
                               "showing a pin pauses it; press r or f to resume."))
        self.trail = QCheckBox("Show travel trail")
        self.trail.clicked.connect(self.map.set_trail)
        box.addWidget(self.trail)
        clear = QPushButton("Clear trail")
        clear.clicked.connect(self.map.clear_track)
        box.addWidget(clear, 0, Qt.AlignLeft)
        column.addWidget(ship)

        lines = QGroupBox("Line colours")
        row = FlowLayout()
        lines.setLayout(row)
        self.color_buttons = {}
        for line, text in (("heading", "Direction line…"), ("view", "View line…")):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, line=line: self.choose_color(line))
            row.addWidget(button)
            self.color_buttons[line] = button
        reset_colors = QPushButton("Reset colours")
        reset_colors.clicked.connect(lambda: (self.map.reset_line_colors(), self.refresh()))
        row.addWidget(reset_colors)
        column.addWidget(lines)

        distance = QGroupBox("Distance sailed")
        row = QHBoxLayout(distance)
        reset = QPushButton("Reset distance")
        reset.clicked.connect(self.map.reset_distance)
        row.addWidget(reset)
        row.addStretch()
        column.addWidget(distance)

        updates = QGroupBox("Updates")
        box = QVBoxLayout(updates)
        self.auto_check = QCheckBox("Check for updates when the app opens")
        self.auto_check.clicked.connect(self.map.set_update_check)
        box.addWidget(self.auto_check)
        check = QPushButton("Check for updates")
        box.addWidget(check, 0, Qt.AlignLeft)
        self.update_message = _wrapped("")
        self.update_message.setTextFormat(Qt.PlainText)
        box.addWidget(self.update_message)
        if updater:
            check.clicked.connect(lambda: updater.check())
            updater.status.connect(self.update_message.setText)
        column.addWidget(updates)

        about = QGroupBox("About")
        box = QVBoxLayout(about)
        self.about = _wrapped(ABOUT.format(version=version, repo=repo))
        self.about.setOpenExternalLinks(True)
        self.about.setTextInteractionFlags(Qt.TextBrowserInteraction)  # links reachable by keyboard
        box.addWidget(self.about)
        column.addWidget(about)
        column.addStretch()

        self.setWidget(page)
        self.setWidgetResizable(True)
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()  # pick up files put in the maps folder by hand

    def choose_color(self, line):
        color = QColorDialog.getColor(QColor(self.map.map.line_colors[line]), self, "Line colour")
        if color.isValid():  # invalid: cancelled
            self.map.set_line_color(line, color.name())
            self.refresh()

    def refresh(self):
        for line, button in self.color_buttons.items():
            swatch = QPixmap(16, 16)
            swatch.fill(QColor(self.map.map.line_colors[line]))
            button.setIcon(QIcon(swatch))
        self.auto_check.setChecked(self.map.wants_update_check())
        self.follow.setChecked(self.map.map.follow)
        self.trail.setChecked(self.map.map.show_trail)
        self.maps.clear()
        for key, label in self.map.map_choices():
            self.maps.addItem(label, key)
        self.maps.setCurrentIndex(self.maps.findData(self.map.current_map))
        self.remove_button.setEnabled(self.map.is_added_map(self.map.current_map))

    def choose_map(self):
        path, _ = QFileDialog.getOpenFileName(self, "Add map", "", "Pictures (*.png *.jpg *.jpeg *.bmp *.webp)")
        if path:
            self._report(self.map.add_map(path))

    def confirm_remove(self):
        key = self.map.current_map
        box = QMessageBox(QMessageBox.Question, "Remove map",
                          "Delete {} from the maps folder?".format(key), QMessageBox.Yes | QMessageBox.No, self)
        box.setTextFormat(Qt.PlainText)  # a file name
        box.setDefaultButton(QMessageBox.No)
        if box.exec() == QMessageBox.Yes:
            self._report(self.map.remove_map(key))

    def _report(self, error):
        self.message.setText(error or "")
        self.refresh()
