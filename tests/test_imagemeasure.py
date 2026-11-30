"""specs/imagemeasure.py on synthetic pictures drawn with Pillow (known pixel geometry -> known mm, +-1 px)."""
import math
import unittest

from PIL import Image, ImageDraw

from specs import imagemeasure as im


def picture(draw_fn, size=(400, 300), mode="L", background=255):
    img = Image.new(mode, size, background)
    draw_fn(ImageDraw.Draw(img))
    return img


def run(img, known, **kw):
    return im.measure(img, known, **kw)   # in memory: no files


class ImageMeasureTests(unittest.TestCase):
    def test_filled_rectangle(self):
        r = run(picture(lambda d: d.rectangle([50, 80, 249, 179], fill=0)), {"width": 100})
        self.assertEqual(r["box_px"], [50, 80, 249, 179])
        self.assertAlmostEqual(r["mm_per_px"], 0.5)
        self.assertEqual(r["size_mm"], [100.0, 50.0])
        self.assertEqual(len(r["outline_mm"]), 4)
        for s in r["stations"]["items"]:
            self.assertAlmostEqual(s["size"], 50.0)

    def test_line_drawing_outline_fills_and_text_is_dropped(self):
        def draw(d):
            d.line([(40, 40), (240, 40), (240, 140), (140, 140), (140, 240), (40, 240), (40, 40)], fill=0, width=3)
            d.text((300, 20), "R25", fill=0)      # loose text, not part of the outline
        r = run(picture(draw), {"height": 100})
        x0, y0, x1, y1 = r["box_px"]
        self.assertLessEqual(abs((x1 - x0 + 1) - 203), 2)
        self.assertEqual(len(r["outline_mm"]), 6)          # the L shape: 6 corners
        widths = [s["size"] for s in r["stations"]["items"] if s.get("at") is not None]
        self.assertTrue(any(abs(w - 100) < 1.5 for w in widths))   # left leg: full height
        self.assertTrue(any(abs(w - 50.5) < 1.5 for w in widths))  # right part: upper half

    def test_circle_and_points_scale(self):
        r = run(picture(lambda d: d.ellipse([100, 50, 299, 249], fill=0)), {"points": [100, 150, 300, 150], "mm": 40})
        self.assertAlmostEqual(r["mm_per_px"], 0.2)
        self.assertLessEqual(abs(r["size_mm"][0] - 40), 0.4)
        mid = r["stations"]["items"][len(r["stations"]["items"]) // 2]
        self.assertLessEqual(abs(mid["size"] - 40 * math.sqrt(1 - (2 * 0.05) ** 2)), 0.6)

    def test_dark_background_photo(self):
        r = run(picture(lambda d: d.rectangle([100, 100, 199, 149], fill=230), background=20), {"width": 10})
        self.assertEqual(r["box_px"], [100, 100, 199, 149])
        self.assertEqual(r["size_mm"], [10.0, 5.0])

    def test_crop(self):
        def draw(d):
            d.rectangle([50, 50, 149, 99], fill=0)
            d.rectangle([250, 50, 389, 280], fill=0)      # bigger shape outside the crop
        r = run(picture(draw), {"width": 100}, crop=[0, 0, 200, 200])
        self.assertEqual(r["size_mm"], [100.0, 50.0])


if __name__ == "__main__":
    unittest.main()
