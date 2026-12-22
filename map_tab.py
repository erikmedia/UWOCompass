"""MapTab: the live map, ported from Lokkedian's UWONavi Tkinter GUI (GPL-3.0)."""
import configparser
import json
import math
import os
import re
import shutil
import threading
import time
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPen, QPolygonF, QShortcut
from PySide6.QtWidgets import (QApplication, QDialog, QLabel, QMenu, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from capture import CaptureError, GameWindow
from core import MAP_COORD_H, MAP_COORD_W, Course, DigitOCR, Odometer, SpeedMeter, Viewport, heading_ray, view_heading
from flow import FlowLayout
from paths import APP_DIR, find

DOT_RADIUS = 5
WRAP_JUMP_FRAC = 0.4
BACKGROUND = QColor("#0a0a1a")
DARK_MAP = "BlueBlackMap.png"
LINE_COLORS = {"heading": "#ffff00", "view": "#ff66ff"}  # travel direction, camera view
MAX_MARKERS = 200
MAP_TYPES = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
MAX_MAP_WIDTH = 8192  # bigger pictures make the app slow and hungry for memory

# Tk key names (as used in UWOCompass.ini) that Qt spells differently.
TK_KEYS = {"escape": "Esc", "prior": "PgUp", "next": "PgDown", "minus": "-",
           "plus": "+", "equal": "="}


def load_config(path):
    cfg = configparser.ConfigParser()
    cfg.read_dict({
        "Map": {"file": "map.png"},
        "Hotkeys": {"recenter": "r", "clear_track": "c", "relock": "l", "follow": "f"},
        "Display": {"show_coords": "true", "show_status": "false", "debug_capture": "false"},
        "Behaviour": {"auto_center_first": "true", "poll_interval": "1.0",
                      "track_max_points": "2000", "ocr_noise_threshold": "0.35",
                      "direction_history_size": "6"},
    })
    cfg.read(path, encoding="utf-8-sig")  # not the locale codepage: cp932 cannot read the ini
    return cfg


class MapView(QWidget):
    """World map: wraps horizontally, drag to pan, wheel to zoom, right-click for markers."""

    markersChanged = Signal()

    def __init__(self, course):
        super().__init__()
        self.course = course
        self.image = Image.new("RGB", (800, 400), (10, 16, 40))
        self.view = Viewport(*self.image.size)
        # sits on the map, so it is there even with the coordinate bar turned off
        self.clear_pin = QPushButton("Clear pin", self)
        self.clear_pin.setFocusPolicy(Qt.TabFocus)  # a click leaves the hotkeys with the map
        self.clear_pin.setCursor(Qt.ArrowCursor)
        self.clear_pin.clicked.connect(lambda: setattr(self, "pin", None))
        self.pin = None  # (label, x, y)
        self.facing = None  # degrees clockwise from north, from the compass
        self._pending_center = None
        self.show_trail = True
        self.markers = []  # your own [(lon, lat)]
        self.line_colors = dict(LINE_COLORS)
        self.follow = self.paused = False  # keep the ship centred; paused after looking elsewhere
        self._cache = (None, None)  # (key, QImage) of the rendered background
        self._drag = None
        self.setMinimumSize(100, 100)
        self.setFocusPolicy(Qt.StrongFocus)

    @property
    def pin(self):
        return self._pin

    @pin.setter
    def pin(self, value):
        self._pin = value
        self.clear_pin.setVisible(value is not None)
        self.update()

    def set_image(self, image):
        self.image = image
        self.view.map_w, self.view.map_h = image.size
        self._cache = (None, None)
        self.keep_ship_centred()  # the offsets were in the old picture's pixels
        self.update()

    def center_on(self, lon, lat):
        self.view.center_on(lon, lat)
        # Before the first show the size isn't final, so centre again when painting.
        self._pending_center = None if self.isVisible() else (lon, lat)
        self.update()

    def resizeEvent(self, event):
        self.clear_pin.adjustSize()
        self.clear_pin.move(self.width() - self.clear_pin.width() - 8, 8)
        self.view.view_w, self.view.view_h = max(1, self.width()), max(1, self.height())
        self.keep_ship_centred()

    def keep_ship_centred(self):
        if self.follow and not self.paused and self.course.pos:
            self.center_on(*self.course.pos)

    def marker_at(self, x, y):
        """Index of the marker whose head is under view pixel (x, y), or None."""
        for index, (lon, lat) in reversed(list(enumerate(self.markers))):
            mx, my = self.view.to_view(lon, lat)
            if (mx - x) ** 2 + (my - 9 - y) ** 2 <= 16 ** 2:
                return index
        return None

    def add_marker(self, lon, lat):
        if len(self.markers) < MAX_MARKERS and (lon, lat) not in self.markers:
            self.markers.append((lon, lat))
            self.markersChanged.emit()
            self.update()

    def remove_marker(self, index):
        del self.markers[index]
        self.markersChanged.emit()
        self.update()

    def clear_markers(self):
        self.markers.clear()
        self.markersChanged.emit()
        self.update()

    def contextMenuEvent(self, event):
        x, y = event.pos().x(), event.pos().y()
        lon, lat = self.view.from_view(x, y)
        near = self.marker_at(x, y)
        menu = QMenu(self)
        menu.addAction("Lon {}, Lat {}".format(lon, lat)).setEnabled(False)
        menu.addSeparator()
        menu.addAction("Add marker here", lambda: self.add_marker(lon, lat))
        menu.addAction("Copy coordinates", lambda: QApplication.clipboard().setText("{}, {}".format(lon, lat)))
        if near is not None:
            menu.addAction("Remove this marker", lambda: self.remove_marker(near))
        menu.addAction("Clear all markers", self.clear_markers).setEnabled(bool(self.markers))
        menu.exec(event.globalPos())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag = self._press = event.position()

    def mouseReleaseEvent(self, event):
        self._drag = None
        self.update()  # redraw sharp

    def mouseMoveEvent(self, event):
        if self._drag is None:
            return
        pos = event.position()
        if (pos - self._press).manhattanLength() >= QApplication.startDragDistance():
            self.paused = True  # not for the jitter of a click
        self.view.pan(pos.x() - self._drag.x(), pos.y() - self._drag.y())
        self._drag = pos
        self.update()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            pos = event.position()
            self.view.zoom_at(pos.x(), pos.y(), delta > 0)
            self.keep_ship_centred()
            self.update()

    def _background(self):
        view = self.view
        scale = view.scale()
        ratio = self.devicePixelRatioF()
        src_w = max(1, int(view.view_w / scale))
        src_h = max(1, int(view.view_h / scale))
        ox = int(view.offset_x) % view.map_w
        oy = int(view.offset_y)
        size = (round(view.view_w * ratio), round(view.view_h * ratio))
        resample = Image.LANCZOS if self._drag is None else Image.BILINEAR  # cheaper while dragging
        key = (ox, oy, src_w, src_h, size, resample)
        if key != self._cache[0]:
            oy2 = min(oy + src_h, view.map_h)
            if ox + src_w <= view.map_w:
                strip = self.image.crop((ox, oy, ox + src_w, oy2))
            else:  # across the seam
                right = self.image.crop((ox, oy, view.map_w, oy2))
                strip = Image.new("RGB", (src_w, oy2 - oy))
                strip.paste(right, (0, 0))
                strip.paste(self.image.crop((0, oy, ox + src_w - view.map_w, oy2)),
                            (right.width, 0))
            data = strip.resize(size, resample).tobytes()
            qimage = QImage(data, size[0], size[1], size[0] * 3, QImage.Format_RGB888).copy()
            qimage.setDevicePixelRatio(ratio)
            self._cache = (key, qimage)
        return self._cache[1]

    def paintEvent(self, event):
        if self._pending_center:
            self.view.center_on(*self._pending_center)
            self._pending_center = None
        painter = QPainter(self)
        painter.fillRect(self.rect(), BACKGROUND)
        painter.drawImage(0, 0, self._background())
        painter.setRenderHint(QPainter.Antialiasing)
        if self.show_trail:
            self._draw_track(painter)
        self._draw_vector(painter)
        self._draw_facing(painter)
        if self.course.pos:
            painter.setPen(QPen(QColor("#ffffff"), 2))
            painter.setBrush(QColor("#ff3333"))
            painter.drawEllipse(QPointF(*self.view.to_view(*self.course.pos)),
                                DOT_RADIUS, DOT_RADIUS)
        if self.pin:
            self._draw_pin(painter)
        for lon, lat in self.markers:
            self._draw_marker(painter, lon, lat)

    def _draw_track(self, painter):
        points = [self.view.to_view(*p) for p in self.course.track]
        painter.setPen(QPen(QColor("#44aaff"), 2))
        for a, b in zip(points, points[1:]):
            if abs(b[0] - a[0]) <= self.view.view_w * WRAP_JUMP_FRAC:
                painter.drawLine(QPointF(*a), QPointF(*b))

    def _draw_vector(self, painter):
        ray = heading_ray(self.view, self.course)
        if not ray:
            return
        (x0, y0), (x1, y1) = ray
        tip = QPointF(x1, y1)
        painter.setPen(QPen(QColor(self.line_colors["heading"]), 1))
        painter.drawLine(QPointF(x0, y0), tip)
        length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        if length:  # arrowhead, same shape as Tk's (8, 10, 3)
            ux, uy = (x1 - x0) / length, (y1 - y0) / length
            back = QPointF(x1 - 10 * ux, y1 - 10 * uy)
            side = QPointF(-uy * 3.5, ux * 3.5)
            painter.setBrush(QColor(self.line_colors["heading"]))
            painter.drawPolygon(QPolygonF(
                [tip, back + side, QPointF(x1 - 8 * ux, y1 - 8 * uy), back - side]))

    def _draw_facing(self, painter):
        """Dashed ray to the edge of the view: where the game camera looks (the solid line is travel)."""
        if self.facing is None or not self.course.pos:
            return
        angle = math.radians(self.facing)
        east, south = math.sin(angle), -math.cos(angle)
        ray = heading_ray(self.view, self.course, (east, south))
        if not ray:
            return
        start, end = QPointF(*ray[0]), QPointF(*ray[1])
        for colour, width, style in (("#000000", 5, Qt.SolidLine), (self.line_colors["view"], 3, Qt.DashLine)):
            painter.setPen(QPen(QColor(colour), width, style))
            painter.drawLine(start, end)
        # the label stays 60 px from the ship, however long the ray is
        x, y = self.view.to_view(*self.course.pos)
        text = "View {}\u00b0".format(round(self.facing) % 360)
        metrics = painter.fontMetrics()
        width = metrics.horizontalAdvance(text) + 8
        x, y = x + 60 * east, y + 60 * south
        box = QRectF(x - 8 - width if east < 0 else x + 8, y - 8, width, metrics.height() + 2)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(10, 22, 40, 220))
        painter.drawRoundedRect(box, 3, 3)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(box, Qt.AlignCenter, text)

    def _draw_marker(self, painter, lon, lat):
        x, y = self.view.to_view(lon, lat)
        painter.setPen(QPen(QColor("#ffffff"), 2))
        painter.drawLine(QPointF(x, y), QPointF(x, y - 12))
        painter.setBrush(QColor("#33ddff"))
        painter.drawEllipse(QPointF(x, y - 15), 5, 5)
        text = "{}, {}".format(lon, lat)
        metrics = painter.fontMetrics()
        box = QRectF(x + 9, y - 25, metrics.horizontalAdvance(text) + 8, metrics.height() + 2)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(10, 22, 40, 200))
        painter.drawRoundedRect(box, 3, 3)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(box, Qt.AlignCenter, text)

    def _draw_pin(self, painter):
        label, lon, lat = self.pin
        x, y = self.view.to_view(lon, lat)
        painter.setPen(QPen(QColor("#ffffff"), 2))
        painter.drawLine(QPointF(x, y), QPointF(x, y - 14))
        painter.setBrush(QColor("#ff9900"))
        painter.drawEllipse(QPointF(x, y - 18), 6, 6)
        if label:
            metrics = painter.fontMetrics()
            box = QRectF(x + 10, y - 28, metrics.horizontalAdvance(label) + 10,
                         metrics.height() + 4)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(10, 22, 40, 220))
            painter.drawRoundedRect(box, 3, 3)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(box, Qt.AlignCenter, label)


class LockDialog(QDialog):
    """Stays on top and locks to whichever game window the user clicks next."""

    def __init__(self, parent, game):
        super().__init__(parent)
        self.game = game
        self.setWindowTitle("Select GVO Instance")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 12)
        layout.addWidget(QLabel("Please click on the GVO instance\n"
                                "you want UWOCompass to track."))
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        layout.addWidget(cancel, alignment=Qt.AlignCenter)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(250)
        self.finished.connect(self.timer.stop)

    def check(self):
        try:
            windows = self.game.find_all()
            active = self.game.backend.active_window() if windows else None
        except CaptureError:
            return
        if active in windows:
            self.game.lock_to(active)
            self.accept()


class MapTab(QWidget):
    _fix = Signal(int, int, float, float)  # lon, lat, speed, time read; from the poll thread
    _status = Signal(str, bool)     # message, is_problem
    _facing = Signal(object)        # degrees or None
    landRequested = Signal(str)     # landing point name, from the route bar

    def __init__(self, base_dir=APP_DIR, game=None):
        super().__init__()
        self.base_dir = Path(base_dir)
        self.state_path = self.base_dir / "UWOCompass.state"
        cfg = load_config(find(self.base_dir, "UWOCompass.ini"))
        self.show_status = cfg.getboolean("Display", "show_status")
        self.debug_capture = cfg.getboolean("Display", "debug_capture")
        self.auto_center = cfg.getboolean("Behaviour", "auto_center_first")
        self.poll_interval = cfg.getfloat("Behaviour", "poll_interval")
        self.course = Course(cfg.getint("Behaviour", "track_max_points"),
                             cfg.getint("Behaviour", "direction_history_size"))
        self.speed = SpeedMeter()
        self.odometer = Odometer()
        self.game = game or GameWindow()
        self.map_file = cfg.get("Map", "file")
        self.maps_dir = self.base_dir / "maps"  # the player's own maps
        self.current_map = self._saved_map()
        self.ocr = None
        self.dialog = None
        self.route, self.route_title, self.route_index = [], "", 0
        self._route_pin = None
        self._first_fix = True
        self._stop = threading.Event()
        self._thread = None
        self._window = None  # top-level window whose geometry we persist

        self._build_ui(cfg.getboolean("Display", "show_coords"))
        for action, slot in (("recenter", self.recenter), ("clear_track", self.clear_track),
                             ("relock", self.relock), ("follow", self.toggle_follow)):
            key = cfg.get("Hotkeys", action).lower()
            shortcut = QShortcut(QKeySequence(TK_KEYS.get(key, key)), self)
            shortcut.setContext(Qt.WindowShortcut)  # only fires while this tab is shown
            shortcut.activated.connect(slot)
        self._fix.connect(self.on_fix)
        self._status.connect(self.set_status)
        self._facing.connect(self.on_facing)

        error = self.load_error = self._load_assets(cfg.getfloat("Behaviour", "ocr_noise_threshold"))
        if error:
            self.set_status(error, True)
            return

        problem = self.game.backend.problem()
        if problem:
            self.set_status(problem, True)
            return
        self.set_status("Running — {}  |  [{}] re-center  [{}] clear track  [{}] re-lock  [{}] follow ship".format(
            self.map_file, *(cfg.get("Hotkeys", a).upper()
                        for a in ("recenter", "clear_track", "relock", "follow"))))
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()
        QTimer.singleShot(100, self._auto_lock)

    def _build_ui(self, show_coords):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.map = MapView(self.course)
        state = self._load_state()
        self.map.show_trail = state.get("trail") is not False
        self.map.follow = state.get("follow") is True
        self.map.markers = self._saved_markers(state)
        self.map.markersChanged.connect(
            lambda: self._save_state(markers=[list(m) for m in self.map.markers]))
        for line in LINE_COLORS:
            saved = state.get(line + "_color")
            if isinstance(saved, str) and QColor.isValidColorName(saved):
                self.map.line_colors[line] = saved
        self.setFocusProxy(self.map)
        layout.addWidget(self.map, 1)

        self.route_bar = QWidget()
        row = FlowLayout()  # the buttons drop under the text when narrow
        self.route_bar.setLayout(row)
        row.setContentsMargins(8, 4, 8, 4)
        self.route_label = QLabel()
        self.route_label.setTextFormat(Qt.PlainText)
        self.route_label.setWordWrap(True)
        self.route_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        row.addWidget(self.route_label)
        self.back_button = QPushButton("◀ Back")
        self.next_button = QPushButton("Next ▶")
        self.land_button = QPushButton("Landing point")
        stop_button = QPushButton("Stop route")
        self.back_button.clicked.connect(lambda: self.show_stop(self.route_index - 1))
        self.next_button.clicked.connect(lambda: self.show_stop(self.route_index + 1))
        self.land_button.clicked.connect(lambda: self.landRequested.emit(self.route[self.route_index]["land"]))
        stop_button.clicked.connect(self.stop_route)
        for button in (self.back_button, self.next_button, self.land_button, stop_button):
            row.addWidget(button)
        layout.addWidget(self.route_bar)
        self.route_bar.hide()

        mono = "font-family: Consolas, 'DejaVu Sans Mono', Menlo; font-size: 11pt;"
        self.info = QWidget()
        self.info.setAttribute(Qt.WA_StyledBackground)
        self.info.setStyleSheet("background: #0a1628;")
        row = FlowLayout(spacing=32)  # wraps when the window is narrow
        self.info.setLayout(row)
        row.setContentsMargins(16, 3, 16, 3)
        self.coord_label = QLabel("Lon: -----   Lat: ----")
        self.coord_label.setStyleSheet("color: #c8d8ff;" + mono)
        self.speed_label = QLabel("Speed: --.-- units/s")
        self.speed_label.setStyleSheet("color: #66ffcc;" + mono)
        row.addWidget(self.coord_label)
        row.addWidget(self.speed_label)
        self.distance_label = QLabel("Distance: 0 units")
        self.distance_label.setStyleSheet("color: #ffcc66;" + mono)
        row.addWidget(self.distance_label)
        layout.addWidget(self.info)
        self.info.setVisible(show_coords)

        self.status_label = QLabel("Initialising…")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            "background: #070d1a; color: #8899bb; padding: 2px 8px; font-size: 9pt;")
        layout.addWidget(self.status_label)
        self.status_label.setVisible(self.show_status)

    def _load_assets(self, noise_threshold):
        nums = find(self.base_dir, "nums.bmp")
        if not nums.exists():
            return "ERROR: nums.bmp not found next to UWOCompass"
        try:
            self.ocr = DigitOCR(nums, noise_threshold)
        except Exception as e:
            return "ERROR loading nums.bmp: {}".format(e)
        error = self._show_map(self._map_path(self.current_map))
        if error and self.current_map != "colour":  # an added map that went bad: fall back
            self.current_map = "colour"
            error = self._show_map(self._map_path("colour"))
        return error

    # -- maps: the two built in, and pictures in the maps folder

    def map_choices(self):
        """[(key, label)]; an added map's key is its file name."""
        try:
            added = sorted((f.name for f in self.maps_dir.iterdir()
                            if f.suffix.lower() in MAP_TYPES and f.is_file()), key=str.casefold)
        except OSError:  # no maps folder, or one we cannot read
            added = []
        return [("colour", "Colour"), ("dark", "Dark")] + [(name, Path(name).stem) for name in added]

    def is_added_map(self, key):
        return key not in ("colour", "dark")

    def _map_path(self, key):
        if self.is_added_map(key):
            return self.maps_dir / key
        return find(self.base_dir, DARK_MAP if key == "dark" else self.map_file)

    @staticmethod
    def _saved_markers(state):
        found = []
        for item in state.get("markers", []) if isinstance(state.get("markers"), list) else []:
            if (isinstance(item, list) and len(item) == 2 and all(type(v) is int for v in item)
                    and 0 <= item[0] <= MAP_COORD_W and 0 <= item[1] <= MAP_COORD_H):
                found.append(tuple(item))
        return found[:MAX_MARKERS]

    def _saved_map(self):
        state = self._load_state()
        key = state.get("map", "dark" if state.get("dark_map") is True else "colour")  # dark_map: up to 1.0.1
        return key if key in [k for k, _ in self.map_choices()] else "colour"  # a list: key may be any JSON

    def _show_map(self, path):
        """Load a map picture onto the view. Returns an error message or None."""
        added = path.parent == self.maps_dir
        if not path.exists():
            if added:
                return "'{}' is no longer in the maps folder.".format(path.name)
            return "ERROR: map file '{}' not found (check UWOCompass.ini)".format(path.name)
        try:
            with Image.open(path) as picture:  # closed at once: Windows cannot replace an open file
                error = self._unfit(picture) if added else None  # may have been copied in by hand
                if error:
                    return error
                self.map.set_image(picture.convert("RGB"))
        except Exception as e:
            return "ERROR loading map: {}".format(e)
        return None

    @staticmethod
    def _unfit(picture):
        """Why an opened picture cannot be a map, or None."""
        width, height = picture.size
        if width > MAX_MAP_WIDTH:
            return "That picture is too large: {} pixels wide at most.".format(MAX_MAP_WIDTH)
        if abs(width - 2 * height) > width // 100:
            return "That picture is {} × {}. A map must be twice as wide as it is tall.".format(width, height)
        return None

    def select_map(self, key):
        """Show one of map_choices() and remember it. Returns an error message or None."""
        error = self._show_map(self._map_path(key))
        if error:
            return error
        self.current_map = key
        self._save_state(map=key)
        return None

    def add_map(self, source):
        """Copy a picture into the maps folder and show it. Returns an error message or None."""
        source = Path(source)
        if source.suffix.lower() not in MAP_TYPES or source.name in ("colour", "dark"):
            return "Choose a PNG, JPG, BMP or WebP picture."
        try:
            with Image.open(source) as picture:
                error = self._unfit(picture)
                if error:
                    return error
                picture.convert("RGB")  # a damaged file fails here, before anything is copied
            self.maps_dir.mkdir(exist_ok=True)
            target = self.maps_dir / source.name
            if source.resolve() != target.resolve():
                part = target.with_name(target.name + ".part")
                try:
                    shutil.copyfile(source, part)
                    os.replace(part, target)
                finally:
                    part.unlink(missing_ok=True)  # left behind only if something failed
        except Exception as e:  # unreadable picture, or a folder we cannot write to
            return "Could not add the map: {}".format(e)
        return self.select_map(target.name)

    def remove_map(self, key):
        """Delete an added map and go back to the colour one. Returns an error message or None."""
        if not self.is_added_map(key):
            return "The built-in maps cannot be removed."
        error = self.select_map("colour")
        if error:
            return error
        try:
            (self.maps_dir / key).unlink(missing_ok=True)  # may be deleted by hand
        except OSError as e:
            return "Could not remove the map: {}".format(e)
        return None

    # ── Public API ──

    def set_pin(self, label, x, y):
        """Draw a labelled marker at game coords and centre on it."""
        self.map.pin = (label, x, y)
        self.map.paused = True  # following would jump straight back to the ship
        self._first_fix = False  # don't let the first position fix jump away from the pin
        self.map.center_on(x, y)

    def start_route(self, title, stops, index=0):
        self.route, self.route_title = list(stops), title
        self.route_bar.setVisible(bool(self.route))
        self.show_stop(index)

    def show_stop(self, index):
        if not 0 <= index < len(self.route):
            return
        self.route_index = index
        stop = self.route[index]
        self.route_label.setText("{}: stop {} of {}{}\n{}. {}".format(
            self.route_title, index + 1, len(self.route),
            " · " + stop["place"] if stop["place"] else " · no place recognised",
            stop["step"], stop["text"]))
        self.back_button.setEnabled(index > 0)
        self.next_button.setEnabled(index < len(self.route) - 1)
        self.land_button.setVisible(bool(stop["land"]))
        if stop["at"]:
            self.set_pin(stop["place"], *map(float, stop["at"]))
            self._route_pin = self.map.pin
        else:
            self.map.pin = None
            self.map.update()

    def stop_route(self):
        self.route = []
        self.route_bar.hide()
        if self.map.pin == self._route_pin:  # keep a pin placed by another "Show on map"
            self.map.pin = None
        self.map.update()

    def shutdown(self):
        """Stop polling and save state."""
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None
        if self.dialog:
            self.dialog.reject()
        self._save_geometry()

    # ── Actions ──

    def wants_update_check(self):
        return self._load_state().get("check_updates") is not False

    def set_update_check(self, on):
        self._save_state(check_updates=on)

    def set_line_color(self, line, color):
        """line: a key of LINE_COLORS; color: "#rrggbb"."""
        self.map.line_colors[line] = color
        self.map.update()
        self._save_state(**{line + "_color": color})

    def reset_line_colors(self):
        for line, color in LINE_COLORS.items():
            self.set_line_color(line, color)

    def set_trail(self, on):
        self.map.show_trail = on
        self.map.update()
        self._save_state(trail=on)

    def set_follow(self, on):
        self.map.follow, self.map.paused = on, False
        self.map.keep_ship_centred()
        self._save_state(follow=on)

    def toggle_follow(self):
        self.set_follow(self.map.paused or not self.map.follow)  # paused: f resumes, as r does

    def recenter(self):
        self.map.paused = False
        if self.course.pos:
            self.map.center_on(*self.course.pos)

    def clear_track(self):
        self.course.track.clear()
        self.map.update()

    def relock(self):
        problem = self.game.backend.problem()
        if problem:
            self.set_status(problem, True)
            return
        self.game.unlock()
        if self.dialog:
            self.dialog.reject()
        self.dialog = LockDialog(self, self.game)
        self.dialog.accepted.connect(lambda: self._show_locked(self.game.locked))
        self.dialog.show()

    def _auto_lock(self):
        """On startup: lock at once if there is one game window, else ask."""
        if self._stop.is_set():
            return
        try:
            windows = self.game.find_all()
            if len(windows) == 1:
                self.game.lock_to(windows[0])
                self._show_locked(windows[0])
            else:
                self.relock()
        except CaptureError as e:
            self.set_status(str(e), True)

    def _show_locked(self, win):
        try:
            self.set_status("Locked to: {}".format(self.game.backend.title(win)))
        except CaptureError as e:
            self.set_status(str(e), True)

    # ── Polling ──

    def _poll_loop(self):
        while not self._stop.is_set():
            try:
                self.poll_once()
            except CaptureError as e:
                self._facing.emit(None)
                self._status.emit(str(e), True)
            except Exception as e:
                self._facing.emit(None)
                self._status.emit("Poll error: {}".format(e), False)
            self._stop.wait(self.poll_interval)

    def poll_once(self):
        win = self.game.get_window()
        if win is None:
            self._facing.emit(None)
            active = self.game.backend.active_window()
            title = "" if active is None else self.game.backend.title(active)
            self._status.emit(
                "Waiting for GVO window — foreground: '{}'".format(title), False)
            return
        region = self.game.capture_region(win)
        if region is None:
            self._facing.emit(None)
            self._status.emit(
                "Unable to determine OCR capture region from game client size", False)
            return
        img = self.game.backend.grab(win, *region)
        result = self.ocr.read_coordinates(img)
        if result is None:  # coords not visible: skip quietly
            self._facing.emit(None)  # not at sea: land has a different compass
            if self.debug_capture:
                self._save_debug(img)
            return
        try:  # the compass is optional: never let it block the coordinates
            compass = self.game.compass_region(win)
            dial = self.game.backend.grab(win, *compass) if compass else None
        except Exception:
            dial = None
        self._facing.emit(view_heading(dial) if dial else None)
        if dial and self.debug_capture:
            self._save_debug(dial, "compass")
        lon, lat = result
        now = time.time()  # when read, not when the GUI gets to it: queued fixes come in bunches
        self._fix.emit(lon, lat, self.speed.add(now, lon, lat), now)

    def _save_debug(self, img, name="capture"):
        try:
            folder = self.base_dir / "debug"
            folder.mkdir(exist_ok=True)
            img.save(folder / (name + ".png"))
            img.resize((img.width * 10, img.height * 10), Image.NEAREST).save(
                folder / (name + "_10x.png"))
        except OSError:
            pass

    def on_fix(self, lon, lat, speed, when):
        self.coord_label.setText("Lon: {:>5}   Lat: {:04d}".format(lon, lat))
        self.speed_label.setText("Speed: {:5.2f} units/s".format(speed))
        self.status_label.setVisible(self.show_status)  # clears an earlier problem
        self.course.update(lon, lat)
        self._show_distance(self.odometer.add(when, lon, lat))
        if self._first_fix and self.auto_center:
            self.map.center_on(lon, lat)
            self._first_fix = False
        self.map.keep_ship_centred()
        self.map.update()

    def reset_distance(self):
        self.odometer.reset()
        self._show_distance(0)

    def _show_distance(self, total):
        self.distance_label.setText("Distance: {:,.0f} units".format(total))

    def on_facing(self, degrees):
        if degrees != self.map.facing:
            self.map.facing = degrees
            self.map.update()

    def set_status(self, message, problem=False):
        self.status_label.setText(message)
        self.status_label.setVisible(problem or self.show_status)

    # ── Window geometry (UWOCompass.state) ──

    def showEvent(self, event):
        super().showEvent(event)
        if self._window is not None:
            return
        self._window = self.window()
        match = re.match(r"(\d+)x(\d+)(?:\+(-?\d+)\+(-?\d+))?$",
                         str(self._load_state().get("geometry", "")))
        if match:
            w, h, x, y = match.groups()
            self._window.resize(int(w), int(h))
            if x is not None:
                self._window.move(int(x), int(y))
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self._save_geometry)
        self._window.installEventFilter(self)
        self.map.setFocus()

    def eventFilter(self, obj, event):
        if obj is self._window and event.type() in (QEvent.Resize, QEvent.Move):
            self._save_timer.start(500)
        return False

    def _load_state(self):
        try:
            state = json.loads(self.state_path.read_text())
            return state if isinstance(state, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_state(self, **values):
        state = self._load_state()
        state.update(values)
        try:
            self.state_path.write_text(json.dumps(state, indent=2))
        except OSError:
            pass

    def _save_geometry(self):
        if self._window is None:
            return
        pos, size = self._window.pos(), self._window.size()
        self._save_state(geometry="{}x{}+{}+{}".format(size.width(), size.height(), pos.x(), pos.y()))
