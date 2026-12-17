import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

import pymupdf

from services import pdf_text
from services.bom_service import infer_materials
from services.pdf_text import Label, Tile, merge_labels, render_tiles
from services.pdf_geometry import legend_detail, legend_region, read_geometry, references
from services.plan_validation import PDF_DETAIL_EDGE, PDF_OVERVIEW_EDGE
from services.wiring import Candidates, candidates, measure
from schemas.wiring import WiringSelection


def outlined_plan():
    # No selectable text. Two dimension baselines, a filled key and one route.
    with pymupdf.open() as doc:
        page = doc.new_page(width=800, height=400)
        page.draw_line((90, 50), (490, 50))
        page.draw_line((60, 80), (60, 280))
        page.draw_rect((90, 80, 490, 280))
        page.draw_rect((550, 145, 595, 151), fill=(.1, .7, .2), color=None)
        page.draw_line((120, 120), (320, 120), color=(.12, .71, .2), width=.65)
        return doc.tobytes()


def labels():
    return [
        Label("All dimensions in millimeters", pymupdf.Rect(320, 320, 490, 332), .99),
        Label("8000", pymupdf.Rect(276, 34, 304, 45), .99),
        Label("4000", pymupdf.Rect(45, 165, 56, 195), .99),
        Label("2 x Data cable", pymupdf.Rect(602, 136, 695, 147), .98),
        Label('INSIDE 25 mm conduit', pymupdf.Rect(602, 149, 726, 160), .98),
        Label("Panel A", pymupdf.Rect(105, 125, 145, 135), .97),
    ]


def selection():
    return WiringSelection.model_validate({
        "references": ["D1", "D2"],
        "routes": [
            {"sample": "L1", "kind": "Cable", "item": "Data cable", "runs": ["R1"]},
            {"sample": "L1", "kind": "Conduit", "item": "25 mm conduit", "runs": ["R1"]},
        ],
    })


class PDFTextTest(TestCase):
    def test_keyed_pdf_does_not_count_tags_or_pipe_descriptions_as_products(self):
        source = Candidates(detail=b"legend", key_bounds=(.6, .1, .9, .9),
                            text=[["Reader", 70, 20], ["R8", 20, 25]])
        swatches = [dict(x=65, y=20, rgb=(0, 60, 200), count=4)]
        answer = {"observation": "Office plan.", "rows": [],
                  "legend": {"key-1": {"equipment_family": "Access", "printed_device_name": "Reader"}},
                  "other_equipment": [{"category": "Reader", "item": "R8", "locations": ["North"]},
                                      {"category": "Network", "item": "Fiber cable inside EMT pipe", "locations": ["Key"]},
                                      {"category": "Alarm", "item": "Siren", "locations": ["Entry", "Entry", "Desk"]}]}
        with (patch("services.bom_service.wiring.candidates", return_value=source),
              patch("services.bom_service.render_sheet", return_value=(1, b"overview")),
              patch("services.bom_service.color_key", return_value=swatches),
              patch("services.bom_service.chat", side_effect=[json.dumps(answer), "{}"]) as chat):
            rows, summary = infer_materials(b"document", "test.pdf", 1)
        self.assertEqual([(row["item"], row["quantity"]) for row in rows], [("Reader", 4), ("Siren", 2)])
        self.assertIn("other_equipment", chat.call_args_list[0].kwargs["format"]["required"])
        self.assertIn("unverified wiring", summary)
        context = chat.call_args_list[0].args[2][1]["content"]
        self.assertIn("Reader", context)
        self.assertNotIn("R8", context)

    def test_native_precedence_low_confidence_and_overlap_disagreement(self):
        box = pymupdf.Rect(10, 20, 110, 30)
        native = Label("11 ft", box)
        warnings = []
        self.assertEqual(merge_labels([native], [Label("17 ft", box, .999)], warnings), [native])
        same = Label("17 ft", box, .99)
        self.assertEqual(merge_labels([], [same, same], warnings), [same])
        self.assertFalse(merge_labels([], [same, Label("71 ft", box, .98)], warnings))
        self.assertFalse(merge_labels([], [Label("1 m", box, .83)], warnings))
        self.assertTrue(warnings)

    def test_tiled_coordinates_and_clipped_labels(self):
        tile = Tile(pymupdf.IRect(300, 600, 500, 900), 2, pymupdf.Rect(0, 0, 500, 500))
        self.assertEqual(tile.to_points([[10, 20], [90, 20], [90, 40], [10, 40]]),
                         pymupdf.Rect(155, 310, 195, 320))
        self.assertIsNone(tile.to_points([[0, 20], [90, 20], [90, 40], [0, 40]]))
        self.assertIsNone(tile.to_points([[10, 20], [900, 20], [900, 40], [10, 40]]))

    def test_region_rendering_preserves_rotation_and_bounds(self):
        with TemporaryDirectory() as temp, pymupdf.open() as doc:
            page = doc.new_page(width=680, height=320)
            page.insert_text((60, 120), "Small label", fontsize=5)
            page.set_rotation(90)
            tiles = render_tiles(doc.tobytes(), Path(temp))
            self.assertGreater(len(tiles), 1)
            self.assertTrue(all(t.page == page.rect for t in tiles))
            self.assertTrue(all(max(t.pixels.width, t.pixels.height) <= pdf_text.TILE_EDGE + 2 for t in tiles))
            self.assertLess(tiles[1].pixels.y0, tiles[0].pixels.y1)
            self.assertAlmostEqual(tiles[-1].pixels.y1 / tiles[-1].scale, page.rect.height, delta=.5)

    def test_key_detail_can_be_on_either_side_and_rotated(self):
        for offset, angle in [(20, 0), (520, 90)]:
            with self.subTest(angle=angle), pymupdf.open() as doc:
                page = doc.new_page(width=800, height=400)
                for y in (10, 60, 110):
                    page.draw_line((offset, y), (offset+200, y))
                for y, color in [(30, (1, 0, 0)), (80, (0, 0, 1))]:
                    page.draw_rect((offset+10, y, offset+50, y+5), color=None, fill=color)
                page.set_rotation(angle)
                data = doc.tobytes()
                region = legend_region(read_geometry(data))
                self.assertIsNotNone(region)
                detail = legend_detail(data, region)
                pix = pymupdf.Pixmap(detail)
                self.assertEqual(pix.width > pix.height, angle == 0)
                self.assertLessEqual(max(pix.width, pix.height), PDF_DETAIL_EDGE + 2)
                self.assertLess(pix.width * pix.height + PDF_OVERVIEW_EDGE**2, 1280**2)
                self.assertIn(bytes((255, 0, 0)), pix.samples)
                self.assertIn(bytes((0, 0, 255)), pix.samples)

    def test_low_quality_readings_are_reported(self):
        warnings = []
        self.assertEqual(merge_labels([], [], warnings), [])
        self.assertIn("difficult to read", " ".join(warnings))

    def test_mixed_feet_and_inches(self):
        sheet = read_geometry(outlined_plan())
        sheet.labels = [Label("12′-6″", pymupdf.Rect(270, 35, 310, 46)),
                        Label("8′-17″", pymupdf.Rect(45, 165, 56, 195))]
        dimensions = references(sheet)
        self.assertEqual(len(dimensions), 1)
        self.assertAlmostEqual(dimensions["D1"][2], 3.81 / 400)

    @skipUnless(os.getenv("TEST_PADDLE_OCR") == "1", "requires local PaddleOCR models")
    def test_installed_ocr_reads_raster_text_over_native_geometry(self):
        with pymupdf.open() as text, pymupdf.open() as doc:
            overlay = text.new_page(width=340, height=200)
            overlay.insert_text((110, 25), "12 m", fontsize=10)
            overlay.insert_text((110, 175), "12 m", fontsize=10)
            overlay.insert_text((263, 98), "Fiber cable", fontsize=9)
            page = doc.new_page(width=340, height=200)
            page.insert_image(page.rect, stream=overlay.get_pixmap(dpi=216).tobytes("png"))
            for y in (31, 160):
                page.draw_line((20, y), (220, y))
            page.draw_line((230, 95), (258, 95), color=(.1, .2, .9))
            page.draw_line((40, 74), (140, 74), color=(.1, .2, .9))
            data = doc.tobytes()
        evidence = candidates(data)
        choice = WiringSelection.model_validate({
            "references": list(evidence.dimensions),
            "routes": [{"sample": "L1", "kind": "Cable", "item": "Fiber cable", "runs": ["R1"]}],
        })
        rows, notes = measure(evidence, choice)
        self.assertEqual([row.quantity for row in rows], [6], (evidence.text, notes))

    @patch("services.pdf_text.recognize", side_effect=lambda data: labels())
    def test_ocr_dimensions_and_multiline_bar_legend(self, _ocr):
        evidence = candidates(outlined_plan())
        rows, notes = measure(evidence, selection())
        self.assertEqual([(r.item, r.quantity) for r in rows], [("Data cable", 8), ("25 mm conduit", 4)],
                         (evidence.hints, notes))
        choice = selection()
        choice.references = ["D1"]
        self.assertFalse(measure(evidence, choice)[0])

    @patch("services.pdf_text.recognize", return_value=labels()[1:])
    def test_no_implied_unit_or_ai_length(self, _ocr):
        response = {"observation": "A panel.", "placements": [],
                    "rows": [{"category": "Cable", "item": "Data cable", "quantity": 40, "unit": "m"}]}
        with patch("services.bom_service.chat", side_effect=[json.dumps(response), "{}"]) as chat:
            rows, summary = infer_materials(outlined_plan(), "test.pdf", 1)
        self.assertFalse(rows)
        self.assertIn("without a verified unit", summary)
        context = chat.call_args_list[0].args[2][1]["content"]
        self.assertIn("Panel A", context)
        self.assertIn("25 mm conduit", context)

    @patch("services.pdf_text.recognize", side_effect=FileNotFoundError)
    def test_missing_runtime_is_reported(self, _ocr):
        evidence = candidates(outlined_plan())
        self.assertFalse(evidence.hints)
        self.assertIn("unavailable", " ".join(evidence.warnings))
