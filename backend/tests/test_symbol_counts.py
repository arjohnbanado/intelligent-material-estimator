from io import BytesIO
from unittest import TestCase

from PIL import Image, ImageDraw

from services.symbol_counts import color_key


class SymbolCountsTest(TestCase):
    def test_table_key_separates_same_color_shapes_and_excludes_samples(self):
        image = Image.new("RGB", (800, 600), "white")
        draw = ImageDraw.Draw(image)
        for x, y in [(300, 340), (45, 95), (690, 225)]:
            draw.ellipse((x, y, x+22, y+22), fill="blue")
        for x, y in [(300, 395), (100, 150)]:
            draw.rectangle((x, y, x+30, y+22), fill="blue")
        draw.line((300, 440, 365, 440), fill="orange", width=4)
        draw.rectangle((60, 280, 83, 303), fill="green")
        buffer = BytesIO()
        image.save(buffer, "PNG")
        marks = color_key(buffer.getvalue(), (.35, .5, .63, .8))
        self.assertEqual([m["count"] for m in marks], [2, 1])

    def test_ambiguous_identical_swatches_do_not_produce_counts(self):
        image = Image.new("RGB", (800, 600), "white")
        draw = ImageDraw.Draw(image)
        for x, y in [(300, 340), (300, 395), (45, 95), (690, 225), (120, 90), (470, 45)]:
            draw.ellipse((x, y, x+22, y+22), fill="blue")
        buffer = BytesIO()
        image.save(buffer, "PNG")
        self.assertEqual(color_key(buffer.getvalue(), (.35, .5, .63, .8)), [])

    def test_vertical_key_excludes_swatches_and_thin_routes(self):
        image = Image.new("RGB", (400, 260), "white")
        pen = ImageDraw.Draw(image)
        for y, color, xs in [(35, "red", [30, 70]), (100, "blue", [54]), (170, "green", [90, 120, 150])]:
            for x in [350, *xs]:
                pen.rectangle((x, y, x + 10, y + 10), fill=color)
            pen.line((xs[0], y + 5, 225, y + 5), fill=color)
        pen.rectangle((350, 215, 360, 225), fill="orange")  # Legend only.
        buf = BytesIO()
        image.save(buf, format="PNG")
        self.assertEqual([entry["count"] for entry in color_key(buf.getvalue())], [2, 1, 3, 0])
