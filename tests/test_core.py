import math
import random
import sys
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import core  # noqa: E402

NUMS = ROOT / "nums.bmp"
BACKGROUND = (60, 90, 120)


def strip(lon, lat):
    """A 60x11 coordinate strip built from the sprites, lon right-justified before the comma."""
    sheet = Image.open(NUMS).convert("RGB")
    img = Image.new("RGB", (core.CAPTURE_W, core.CAPTURE_H), BACKGROUND)
    text = str(lon).rjust(5) + " " + "{:04d}".format(lat)
    for i, ch in enumerate(text):
        if ch == " ":
            continue
        cell = sheet.crop((int(ch) * 6, 0, int(ch) * 6 + 6, 11))
        cell.putdata([BACKGROUND if p == (255, 0, 0) else p for p in cell.getdata()])
        img.paste(cell, (i * 6, 0))
    return img


class OcrTest(unittest.TestCase):
    def setUp(self):
        self.ocr = core.DigitOCR(NUMS, 0.35)

    def test_round_trip(self):
        rng = random.Random(1)
        cases = [(0, 0), (97, 2496), (16384, 8192), (1234, 5), (56789 % 16384, 6780)]
        cases += [(rng.randrange(16385), rng.randrange(8193)) for _ in range(300)]
        for lon, lat in cases:
            self.assertEqual(self.ocr.read_coordinates(strip(lon, lat)), (lon, lat))

    def test_rejects_blank_and_out_of_range(self):
        self.assertIsNone(self.ocr.read_coordinates(Image.new("RGB", (60, 11), BACKGROUND)))
        self.assertIsNone(self.ocr.read_coordinates(strip(20000, 100)))
        self.assertIsNone(self.ocr.read_coordinates(strip(100, 9000)))


class MathTest(unittest.TestCase):
    def test_wrap_and_speed(self):
        self.assertEqual(core.wrap_delta(16380), -4)
        self.assertEqual(core.wrap_delta(-16380), 4)
        meter = core.SpeedMeter()
        meter.add(0.0, 16380, 0)
        self.assertEqual(meter.add(2.0, 4, 6), 5.0)  # hypot(8, 6) / 2s
        meter.add(10.0, 4, 6)  # window dropped the old points: speed is kept
        self.assertEqual(meter.speed, 5.0)

    def test_course(self):
        course = core.Course(track_max=2, history_size=3)
        course.update(10, 10)
        self.assertEqual(course.track, [])
        self.assertIsNone(course.direction())
        for x in (20, 30, 40):
            course.update(x, 10)
        self.assertEqual(course.track, [(30, 10), (40, 10)])
        self.assertEqual(course.direction(), (10.0, 0.0))

    def test_direction_across_seam(self):
        course = core.Course()
        course.update(16380, 100)
        course.update(4, 100)
        self.assertEqual(course.direction(), (8.0, 0.0))

    def test_projection(self):
        view = core.Viewport(4096, 2048, 1000, 512)  # scale 0.25
        self.assertEqual(view.to_view(8192, 4096), (512.0, 256.0))
        view.center_on(0, 4096)  # centred on the seam
        self.assertEqual(view.to_view(0, 4096), (500.0, 256.0))
        self.assertLess(view.to_view(16000, 0)[0], 500)
        view.zoom_at(500, 256, True)
        x, y = view.to_view(0, 4096)
        self.assertAlmostEqual(x, 500)
        self.assertAlmostEqual(y, 256)
        view.pan(0, 10000)
        self.assertEqual(view.offset_y, 0.0)
        for _ in range(40):
            view.zoom_at(0, 0, True)
        self.assertEqual(view.zoom, core.MAX_ZOOM)

    def test_heading_ray(self):
        view = core.Viewport(4096, 2048, 1024, 512)  # whole map visible
        course = core.Course()
        course.update(16000, 4096)
        course.update(16100, 4096)  # due east, near the seam
        (x0, y0), (x1, y1) = core.heading_ray(view, course)
        self.assertAlmostEqual(x0, 16100 / 16)
        self.assertEqual((x1, y1), (1024, 256))
        view.offset_x = 2048.0  # ship is now drawn on the left half, ray still goes right
        (x0, _), (x1, _) = core.heading_ray(view, course)
        self.assertLess(x0, x1)
        self.assertEqual(x1, 1024)
        start, (x1, y1) = core.heading_ray(view, course, (0.0, -1.0))  # looking north, not east
        self.assertAlmostEqual(x1, start[0])
        self.assertEqual(y1, 0)

    def test_capture_region(self):
        self.assertEqual(core.capture_region(1600, 1024), (1528, 751, 60, 11))
        self.assertIsNone(core.capture_region(60, 1024))
        self.assertIsNone(core.capture_region(1600, 200))


class FromViewTest(unittest.TestCase):
    def test_is_the_inverse_of_to_view(self):
        view = core.Viewport(4096, 2048, 800, 500)
        view.center_on(16000, 2300)
        view.zoom_at(300, 200, True)
        for lon, lat in ((16000, 2300), (200, 4000), (16300, 100)):
            x, y = view.to_view(lon, lat)
            got_lon, got_lat = view.from_view(x, y)
            gap = abs(got_lon - lon)
            self.assertLessEqual(min(gap, core.MAP_COORD_W - gap), 6)  # across the seam too
            self.assertLessEqual(abs(got_lat - lat), 6)
        self.assertEqual(view.from_view(0, -99999)[1], 0)  # off the top of the map


class OdometerTest(unittest.TestCase):
    def test_counts_sailing_but_not_leaps_or_gaps(self):
        meter = core.Odometer()
        meter.add(0, core.MAP_COORD_W - 3, 0)
        self.assertEqual(meter.add(1, 0, 4), 5.0)  # across the map seam
        self.assertEqual(meter.add(2, 5000, 4), 5.0)  # a leap
        self.assertEqual(meter.add(3, 5003, 8), 10.0)
        self.assertEqual(meter.add(60, 5006, 12), 10.0)  # a long gap
        meter.reset()
        self.assertEqual(meter.add(61, 5009, 16), 5.0)


class CompassTest(unittest.TestCase):
    """Crops of real game screenshots, camera turned four ways."""

    def test_real_compass(self):
        # the camera was turned by hand to roughly N/E/S/W
        for name, expected in (("north", 0), ("east", 89), ("south", 178), ("west", 269)):
            heading = core.view_heading(Image.open(ROOT / "tests" / "compass" / (name + ".png")))
            self.assertLess(abs((heading - expected + 180) % 360 - 180), 2, name)

    def _marker_at(self, heading):
        """The north crop with its marker moved to `heading` along the tilted rim."""
        img = Image.open(ROOT / "tests" / "compass" / "north.png").convert("RGB")
        px = img.load()
        sprite = [(x - 58, y - 12, px[x, y]) for y in range(105) for x in range(117)
                  if px[x, y][0] > 190 and px[x, y][2] < 120]
        for x, y, _ in sprite:
            px[x + 58, y + 12] = BACKGROUND
        a = math.radians(-heading)
        k = 1 + 0.2 * math.cos(a)  # far side squashed by perspective
        cx = core.COMPASS_HALF_W + core.COMPASS_PIVOT_RX * math.sin(a) / k
        cy = core.COMPASS_HALF_H - core.COMPASS_PIVOT_UP - core.COMPASS_PIVOT_RY * math.cos(a) / k
        for x, y, c in sprite:
            px[round(cx + x), round(cy + y)] = c
        return img

    def test_every_angle(self):
        for heading in range(0, 360, 5):
            got = core.view_heading(self._marker_at(heading))
            self.assertLess(abs((got - heading + 180) % 360 - 180), 2, heading)

    def test_no_guess_with_yellow_on_both_sides(self):
        img = self._marker_at(0)
        for x in range(54, 62):  # a second yellow blob on the rim opposite the marker
            for y in range(88, 96):
                img.putpixel((x, y), (230, 210, 40))
        self.assertIsNone(core.view_heading(img))

    def test_no_guess_without_a_clear_marker(self):
        img = Image.open(ROOT / "tests" / "compass" / "north.png").convert("RGB")
        self.assertIsNone(core.view_heading(Image.new("RGB", img.size, BACKGROUND)))
        self.assertIsNone(core.view_heading(Image.new("RGB", img.size, (230, 210, 40))))  # all yellow

    def test_region(self):
        self.assertEqual(core.compass_region(1280, 720), (1130, 606, 117, 105))
        self.assertIsNone(core.compass_region(100, 100))


if __name__ == "__main__":
    unittest.main()
