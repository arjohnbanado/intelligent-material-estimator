from io import BytesIO
from unittest import TestCase

from PIL import Image, ImageDraw

from services.symbol_counts import color_key


class SymbolCountsTest(TestCase):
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
