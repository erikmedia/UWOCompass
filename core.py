"""Digit OCR and map/heading math, ported from Lokkedian's UWONavi (GPL-3.0). No GUI."""
import math

from PIL import Image

SPRITE_W, SPRITE_H = 6, 11  # nums.bmp sprite size

# Coordinate strip placement inside the game client.
COORD_RIGHT_MARGIN = 12
COORD_BOTTOM_MARGIN = 273
CAPTURE_W = SPRITE_W * 10  # 5 lon digits + comma + 4 lat digits
CAPTURE_H = SPRITE_H

# Game world size; longitude wraps.
MAP_COORD_W, MAP_COORD_H = 16384, 8192

ZOOM_STEP, MAX_ZOOM = 1.15, 16.0


class DigitOCR:
    """Matches the coordinate strip "  lon,lat" against the digit sprites in nums.bmp."""

    def __init__(self, nums_path, noise_threshold=0.20):
        self.noise_threshold = noise_threshold
        img = Image.open(nums_path).convert("RGB")
        self.sprites = []
        for d in range(10):
            px = img.crop((d * SPRITE_W, 0, (d + 1) * SPRITE_W, SPRITE_H)).load()
            pat = []
            for y in range(SPRITE_H):
                for x in range(SPRITE_W):
                    r, g, b = px[x, y]
                    if (r, g, b) == (255, 0, 0):
                        pat.append(None)  # sprite background, ignored
                    else:
                        pat.append(0 if (r + g + b) / 3 < 50 else 1)
            self.sprites.append(pat)

    def _match(self, region):
        """(digit, score) for one 6x11 cell; score 0 is perfect, 1 is worst."""
        px = region.convert("RGB").load()
        cells = []
        for y in range(SPRITE_H):
            for x in range(SPRITE_W):
                v = sum(px[x, y]) / 3
                cells.append(1 if v > 200 else 0 if v < 40 else -1)
        best_digit, best_score = -1, float("inf")
        for d, pat in enumerate(self.sprites):
            care = [(c, e) for c, e in zip(cells, pat) if e is not None]
            score = sum(c != e for c, e in care) / len(care) if care else 1.0
            if score < best_score:
                best_digit, best_score = d, score
        return best_digit, best_score

    def read_coordinates(self, img):
        """(lon, lat), or None if the display is absent or too noisy to trust."""
        img_w, img_h = img.size
        comma_x = SPRITE_W * 5
        total = 0.0

        lat = []
        for n in range(1, 5):
            x0 = comma_x + SPRITE_W * n
            if x0 + SPRITE_W > img_w:
                return None
            digit, score = self._match(img.crop((x0, 0, x0 + SPRITE_W, img_h)))
            if score > self.noise_threshold:
                return None
            lat.append(digit)
            total += score

        lon = []
        for n in range(1, 6):
            x1 = comma_x - SPRITE_W * (n - 1)
            x0 = x1 - SPRITE_W
            if x0 < 0:
                break
            digit, score = self._match(img.crop((x0, 0, x1, img_h)))
            if score > self.noise_threshold:
                break
            lon.append(digit)
            total += score

        if not lon or total / (4 + len(lon)) > 0.15:
            return None
        lon_v = int("".join(map(str, reversed(lon))))
        lat_v = int("".join(map(str, lat)))
        if not (0 <= lon_v <= MAP_COORD_W and 0 <= lat_v <= MAP_COORD_H):
            return None
        return lon_v, lat_v


def capture_region(client_w, client_h):
    """(x, y, w, h) of the coordinate strip in the client area, or None if it doesn't fit."""
    x = client_w - COORD_RIGHT_MARGIN - CAPTURE_W
    y = client_h - COORD_BOTTOM_MARGIN
    if x < 0 or y < 0 or x + CAPTURE_W > client_w or y + CAPTURE_H > client_h:
        return None
    return x, y, CAPTURE_W, CAPTURE_H


# The compass: centre measured from the client's bottom-right corner, drawn as a
# slightly flattened circle with a yellow north marker on its rim.
COMPASS_RIGHT, COMPASS_BOTTOM = 92, 62
COMPASS_RX, COMPASS_RY = 45.75, 39.75
COMPASS_HALF_W, COMPASS_HALF_H = 58, 52
# The dial is a tilted disc seen in perspective (far half squashed), so its true centre,
# where the east/west markers line up, sits above the ellipse's. Seen from there the
# marker's angle is exact: atan2(x / PIVOT_RX, -y / PIVOT_RY).
COMPASS_PIVOT_UP, COMPASS_PIVOT_RX, COMPASS_PIVOT_RY = 7.5, 45.95, 38.2


def compass_region(client_w, client_h):
    """(x, y, w, h) of the compass in the client area, or None if it doesn't fit."""
    x = client_w - COMPASS_RIGHT - COMPASS_HALF_W
    y = client_h - COMPASS_BOTTOM - COMPASS_HALF_H
    if x < 0 or y < 0:
        return None
    return x, y, 2 * COMPASS_HALF_W + 1, 2 * COMPASS_HALF_H + 1


def view_heading(img):
    """Where the camera faces, degrees clockwise from north, or None if the marker isn't clear."""
    vx = vy = 0.0
    count = 0
    for i, (r, g, b) in enumerate(img.convert("RGB").getdata()):
        if r > 190 and g > 165 and b < 120 and r - b > 100:  # the marker's yellow
            x = i % img.width - COMPASS_HALF_W
            y = i // img.width - COMPASS_HALF_H
            if 0.65 < math.hypot(x / COMPASS_RX, y / COMPASS_RY) < 1.35:  # only on the rim
                x /= COMPASS_PIVOT_RX
                y = (y + COMPASS_PIVOT_UP) / COMPASS_PIVOT_RY
                d = math.hypot(x, y)
                vx += x / d
                vy += y / d
                count += 1
    # too few pixels, or yellow in several places on the rim: don't guess
    if count < 8 or math.hypot(vx, vy) / count < 0.9:
        return None
    north = math.degrees(math.atan2(vx, -vy))  # where N sits, clockwise from the top
    return -north % 360


def wrap_delta(dlon):
    """Shortest signed longitude difference across the seam."""
    if abs(dlon) > MAP_COORD_W / 2:
        dlon -= math.copysign(MAP_COORD_W, dlon)
    return dlon


class SpeedMeter:
    """Distance over time across a moving window."""

    def __init__(self, window=4.0):
        self.window = window
        self.history = []  # (time, lon, lat)
        self.speed = 0.0

    def add(self, now, lon, lat):
        self.history.append((now, lon, lat))
        self.history = [p for p in self.history if p[0] >= now - self.window]
        h = self.history
        if len(h) >= 2:
            dist = sum(math.hypot(wrap_delta(b[1] - a[1]), b[2] - a[2])
                       for a, b in zip(h, h[1:]))
            elapsed = h[-1][0] - h[0][0]
            self.speed = dist / elapsed if elapsed > 0 else 0.0
        return self.speed


class Odometer:
    """Distance sailed, in map units. Leaps and long gaps are not sailing."""

    MAX_SPEED = 100  # units per second; anything faster is a jump, not a ship
    MAX_GAP = 10  # seconds without a position

    def __init__(self):
        self.total = 0.0
        self.last = None  # (time, lon, lat)

    def add(self, now, lon, lat):
        if self.last:
            then, x, y = self.last
            step = math.hypot(wrap_delta(lon - x), lat - y)
            if 0 < now - then <= self.MAX_GAP and step <= self.MAX_SPEED * (now - then):
                self.total += step
        self.last = (now, lon, lat)
        return self.total

    def reset(self):
        self.total = 0.0


class Course:
    """Current position, the previous distinct ones, and the track."""

    def __init__(self, track_max=2000, history_size=6):
        self.track_max = track_max
        self.history_size = history_size
        self.track = []
        self.history = []  # last distinct coords, for the heading fit
        self.pos = self.c = self.p = self.r = None

    def update(self, lon, lat):
        new = (lon, lat)
        if self.c is None:
            self.c = self.p = self.r = new
            self.history = [new]
        else:
            if new != self.p:
                self.r, self.p = self.p, self.c
                self.history.append(new)
                if len(self.history) > self.history_size:
                    self.history.pop(0)
            self.c = new
        self.pos = new
        if new != self.p:
            self.track.append(new)
            if len(self.track) > self.track_max:
                self.track.pop(0)

    def direction(self):
        """(dlon, dlat) heading in game units per reading, or None."""
        if self.c is None or self.c == self.p == self.r:
            return None
        n = len(self.history)
        if n >= 2:  # least-squares slope, longitudes unwrapped around the first
            base = self.history[0][0]
            lons = [base + wrap_delta(lon - base) for lon, _ in self.history]
            lats = [lat for _, lat in self.history]
            t_mean = (n - 1) / 2.0
            ss = sum((t - t_mean) ** 2 for t in range(n))
            lon_mean, lat_mean = sum(lons) / n, sum(lats) / n
            dlon = sum((t - t_mean) * (lons[t] - lon_mean) for t in range(n)) / ss
            dlat = sum((t - t_mean) * (lats[t] - lat_mean) for t in range(n)) / ss
        else:
            ref = self.p if self.c != self.p else self.r
            dlon = wrap_delta(self.c[0] - ref[0])
            dlat = self.c[1] - ref[1]
        return None if dlon == 0 and dlat == 0 else (dlon, dlat)


class Viewport:
    """Which part of the map image is on screen. Offsets are map pixels; x wraps."""

    def __init__(self, map_w, map_h, view_w=800, view_h=500):
        self.map_w, self.map_h = map_w, map_h
        self.view_w, self.view_h = view_w, view_h
        self.offset_x = self.offset_y = 0.0
        self.zoom = 1.0

    def scale(self):
        return (self.view_h / self.map_h) * self.zoom

    def _clamp_y(self, y):
        return max(0.0, min(max(0.0, self.map_h - self.view_h / self.scale()), y))

    def map_xy(self, lon, lat):
        return (lon / MAP_COORD_W) * self.map_w, (lat / MAP_COORD_H) * self.map_h

    def to_view(self, lon, lat):
        x, y = self.map_xy(lon, lat)
        s = self.scale()
        return ((x - self.offset_x) % self.map_w) * s, (y - self.offset_y) * s

    def from_view(self, x, y):
        """Game (lon, lat) under view pixel (x, y), the inverse of to_view."""
        s = self.scale()
        lon = ((self.offset_x + x / s) % self.map_w) / self.map_w * MAP_COORD_W
        lat = max(0.0, min(float(MAP_COORD_H), (self.offset_y + y / s) / self.map_h * MAP_COORD_H))
        return round(lon), round(lat)

    def center_on(self, lon, lat):
        x, y = self.map_xy(lon, lat)
        s = self.scale()
        self.offset_x = (x - self.view_w / s / 2) % self.map_w
        self.offset_y = self._clamp_y(y - self.view_h / s / 2)

    def pan(self, dx, dy):
        """Drag by (dx, dy) view pixels."""
        s = self.scale()
        self.offset_x = (self.offset_x - dx / s) % self.map_w
        self.offset_y = self._clamp_y(self.offset_y - dy / s)

    def zoom_at(self, x, y, zoom_in):
        """One zoom step, keeping the map point under view pixel (x, y) fixed."""
        new = max(1.0, min(MAX_ZOOM, self.zoom * (ZOOM_STEP if zoom_in else 1 / ZOOM_STEP)))
        if new == self.zoom:
            return
        old = self.scale()
        self.zoom = new
        s = self.scale()
        mx, my = self.offset_x + x / old, self.offset_y + y / old
        self.offset_x = (mx - x / s) % self.map_w
        self.offset_y = self._clamp_y(my - y / s)


def heading_ray(view, course, direction=None):
    """View-pixel segment ((x0, y0), (x1, y1)) of the heading ray, arrow at the end; or None.

    The ray starts at the ship and may re-enter the view across the map seam.
    """
    if direction is None:  # no direction given: the ship's own course
        direction = course.direction()
    if direction is None or course.c is None:
        return None
    mw = view.map_w
    dx = direction[0] / MAP_COORD_W * mw
    dy = direction[1] / MAP_COORD_H * view.map_h
    s = view.scale()
    sx, sy = view.map_xy(*course.c)

    # Viewport relative to the ship, plus copies one map width to each side.
    left = view.offset_x - sx
    right = view.offset_x + view.view_w / s - sx
    top = view.offset_y - sy
    bottom = view.offset_y + view.view_h / s - sy
    copies = [(left + k, right + k) for k in (0, -mw, mw)]

    candidates = [v for v in copies if (v[1] > 0 if dx >= 0 else v[0] < 0)]
    if not candidates:
        return None
    encasing = [v for v in candidates if v[0] <= 0 <= v[1]]
    if encasing:
        left, right = encasing[0]
    elif dx >= 0:
        left, right = min(candidates, key=lambda v: v[0])
    else:
        left, right = max(candidates, key=lambda v: v[1])

    eps = 1e-9
    hits = []  # (t along ray, view point on that edge)
    if dx != 0:
        for edge, vx in ((left, 0), (right, view.view_w)):
            t = edge / dx
            y = t * dy
            if t >= 0 and top - eps <= y <= bottom + eps:
                hits.append((t, (vx, (y - top) / (bottom - top) * view.view_h)))
    if dy != 0:
        for edge, vy in ((top, 0), (bottom, view.view_h)):
            t = edge / dy
            x = t * dx
            if t >= 0 and left - eps <= x <= right + eps:
                hits.append((t, ((x - left) / (right - left) * view.view_w, vy)))

    unique = []
    for hit in hits:
        if not any(abs(hit[0] - u[0]) < eps for u in unique):
            unique.append(hit)
    unique.sort(key=lambda h: h[0])
    if not unique:
        return None
    if left <= 0 <= right and top <= 0 <= bottom:  # ship on screen
        return view.to_view(*course.c), unique[-1][1]
    if len(unique) < 2:  # corner touch only
        return None
    return unique[0][1], unique[-1][1]
