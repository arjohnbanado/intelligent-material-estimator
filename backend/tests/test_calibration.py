from math import pi
from unittest import TestCase, skipUnless
from unittest.mock import patch

import pymupdf

from schemas.wiring import WiringSelection
from services import pdf_text
from services.pdf_text import Label
from services.wiring import candidates, explicit_routes, measure


def sheet(values, note="", curve=False):
    with pymupdf.open() as doc:
        page = doc.new_page(width=640, height=360)
        for y, value in zip((60, 300, 335, 25), values):
            # The dimension baseline intentionally stops short of its ticks.
            page.draw_line((44, y), (436, y))
            for x in (40, 440):
                page.draw_line((x, y-10), (x, y+10))
            page.insert_text((240 - pymupdf.get_text_length(value) / 2, y-5), value)
        if note:
            page.insert_text((450, 280), note)
        color = (0, .4, 1)
        if curve:
            # Quarter circle, radius 100, cubic approximation.
            page.draw_bezier((80, 100), (135.2285, 100), (180, 144.7715), (180, 200), color=color)
        else:
            page.draw_polyline([(80, 100), (240, 100), (240, 200), (360, 200)], color=color)
        page.draw_line((450, 175), (495, 175), color=color)
        page.insert_text((501, 180), "Data cable")
        return candidates(doc.tobytes())


def measure_cable(source):
    choice = WiringSelection(references=list(source.dimensions), routes=[
        dict(sample="L1", kind="Cable", item="Data cable", runs=["R1"])])
    return measure(source, choice)[0]


class CalibrationTest(TestCase):
    def test_endpoints_and_drawing_units(self):
        for note in ("Units: mm", "All dimensions are in millimetres"):
            source = sheet(["20,000", "20000"], note)
            self.assertEqual(measure_cable(source)[0].quantity, 19)
            self.assertEqual(source.report["status"], "verified")
            ref = source.report["references"][0]
            self.assertEqual((ref["start"], ref["end"]), ((40, 60), (440, 60)))
            self.assertEqual(ref["distance"], 400)
            self.assertEqual(ref["reference_meters"], 20)

    def test_area_supports_only_provisional_decimal_dimensions(self):
        source = sheet(["20.00", "20,00"], "Office 56.74 sqm")
        row, = measure_cable(source)
        self.assertEqual((row.quantity, row.unit), (19, "m (provisional)"))
        self.assertIn("56.74 sqm", source.report["reason"])
        self.assertEqual(source.report["status"], "provisional")

    def test_separate_title_block_fields(self):
        source = sheet(["300", "300"])
        source.labels.extend([Label("UNITS", pymupdf.Rect(450, 290, 490, 300)),
                              Label("ft", pymupdf.Rect(453, 304, 469, 315))])
        self.assertEqual(measure_cable(source)[0].quantity, 86.868)
        self.assertEqual(source.report["status"], "verified")

    def test_ruled_legend_and_separate_conduit_sizes(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=740, height=420)
            page.draw_line((40, 60), (440, 60))
            page.insert_text((230, 55), "40 m")
            for y in (80, 130, 180):
                page.draw_line((440, y), (700, y))
            for y, color, size in ((105, (.1, .7, .2), 25), (155, (.7, .2, .8), 32)):
                page.draw_rect((455, y-3, 500, y+3), fill=color, color=None)
                page.insert_text((510, y+4), f"2 x Data cable inside {size} mm conduit")
                page.draw_polyline([(90, y), (190, y), (190, y+40)], color=color)
            source = candidates(doc.tobytes())
        choice = explicit_routes(source)
        self.assertIsNotNone(choice, source.hints)
        rows, _ = measure(source, choice)
        self.assertEqual({r.item: r.quantity for r in rows},
                         {"Data cable": 56, "25 mm conduit": 14, "32 mm conduit": 14})

    def test_unresolved_units_preserve_digital_path(self):
        for note in ("", "32 mm pipe", "Units: mm   Units: cm"):
            source = sheet(["20000", "20000"], note)
            self.assertFalse(measure_cable(source))
            self.assertEqual(source.report["status"], "unresolved")
            material, = source.report["materials"]
            self.assertIsNone(material["quantity_meters"])
            self.assertEqual(material["digital_pathway"], 380)
            self.assertEqual(len(source.report["runs"]["R1"]["segments"]), 3)

    def test_corroboration_and_conflict(self):
        source = sheet(["20 m", "20000"])
        self.assertEqual(measure_cable(source)[0].unit, "m (provisional)")
        self.assertEqual(source.report["references"][1]["unit"], "mm")
        self.assertFalse(measure_cable(sheet(["20 m", "20 m"], "Scale 1:100")))
        self.assertFalse(measure_cable(sheet(["20 m", "199"])))
        self.assertFalse(measure_cable(sheet(["20 m", "20 m"], "NOT TO SCALE")))

    def test_one_ocr_fragment_excluded_but_native_conflict_blocks(self):
        source = sheet(["20.00", "20.00", "20.00", "2"], "Units: m")
        self.assertFalse(measure_cable(source))
        source.ocr_dimensions = set(source.dimensions)
        self.assertEqual(measure_cable(source)[0].quantity, 19)
        self.assertIn("excluded", source.report["references"][-1])

    def test_paper_scale_is_provisional_and_does_not_apply_to_pixels(self):
        source = sheet([], "SCALE 1:100")
        row, = measure_cable(source)
        self.assertAlmostEqual(row.quantity, 380 * .0254 * 100 / 72, places=3)
        self.assertEqual(row.unit, "m (provisional)")
        source.space = "pixel"
        self.assertFalse(measure_cable(source))

    def test_vector_curve_uses_arc_length(self):
        source = sheet(["20 m"], curve=True)
        row, = measure_cable(source)
        self.assertAlmostEqual(row.quantity, 50 * pi * .05, delta=.01)

    @skipUnless(pdf_text.PYTHON.is_file(), "requires local OpenCV worker")
    def test_raster_reference_and_two_turns(self):
        # Supply known OCR boxes to isolate the real OpenCV measurement.
        labels = [Label("20 m", pymupdf.Rect(217, y-20, 250, y-5), .99) for y in (60, 300)]
        labels.append(Label("Data cable", pymupdf.Rect(501, 164, 590, 184), .99))
        with pymupdf.open() as doc:
            page = doc.new_page(width=640, height=360)
            for y in (60, 300):
                page.draw_line((40, y), (440, y), width=1.5)
                page.insert_text((217, y-6), "20 m", fontsize=16)
            style = dict(color=(0, .4, 1), width=2)
            page.draw_polyline([(80, 100), (240, 100), (240, 200), (360, 200)], **style)
            page.draw_line((450, 175), (495, 175), **style)
            page.insert_text((501, 180), "Data cable", fontsize=16)
            png = page.get_pixmap().tobytes("png")
            jpeg = page.get_pixmap().tobytes("jpg", jpg_quality=88)
        with pymupdf.open() as scan:
            page = scan.new_page(width=320, height=180)
            page.insert_image(page.rect, stream=png)
            pdf = scan.tobytes()
        for name, data in (("test.png", png), ("test.jpg", jpeg), ("scan.pdf", pdf)):
            with self.subTest(name=name), patch("services.pdf_text.recognize", return_value=labels):
                source = candidates(data, name)
                self.assertEqual(source.space, "pixel")
                row, = measure_cable(source)
                self.assertAlmostEqual(row.quantity, (160 + 100 + 120) * 20 / 400, delta=.3)
                self.assertAlmostEqual(source.report["references"][0]["distance"], 400, delta=2)
