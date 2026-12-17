from dataclasses import replace
from io import BytesIO
import json
import math
from unittest import TestCase
from unittest.mock import patch

import pymupdf
from PIL import Image

from schemas.wiring import WiringSelection
from services.bom_service import infer_materials
from services.pdf_geometry import Line
from services.wiring import candidates, material_spec, measure, union_length
from tests import test_cookie_auth


def drawing(height="10 m", rotation=0):
    with pymupdf.open() as doc:
        page = doc.new_page(width=760, height=420)
        page.insert_text((90, 33), "OFFICE WIRING PLAN", fontsize=16)
        page.draw_rect((100, 100, 500, 300))
        page.draw_line((100, 70), (500, 70))
        page.insert_text((284, 64), "20 m")
        page.draw_line((65, 100), (65, 300))
        page.insert_text((60, 211), height, rotate=90)
        for x in (100, 500):
            page.draw_line((x, 65), (x, 100))
        for y in (100, 300):
            page.draw_line((60, y), (100, y))
        page.draw_line((300, 100), (300, 170))
        page.draw_line((300, 205), (300, 300))
        page.insert_text((121, 125), "Office")
        page.insert_text((342, 125), "Reception")
        page.insert_text((540, 110), "LEGEND", fontsize=14)
        red, blue = (1, 0, 0), (0, 0, 1)
        for y, color, label in [(140, red, "2 x Cat6 cable"), (180, blue, "PVC conduit")]:
            page.draw_line((540, y), (580, y), color=color, width=2)
            page.insert_text((590, y+4), label)
        page.draw_circle((550, 220), 6, color=red, fill=red)
        page.insert_text((590, 224), "Sensor")
        page.draw_circle((150, 150), 6, color=red, fill=red)
        page.draw_polyline([(150, 150), (250, 150), (250, 250)], color=red, width=2)
        page.draw_line((250, 250), (450, 250), color=(.96, .02, 0), width=2)
        page.draw_line((250, 150), (150, 150), color=red, width=2)
        page.draw_line((200, 150), (250, 150), color=red, width=2)
        page.draw_polyline([(150, 160), (240, 160), (240, 260), (450, 260)], color=blue, width=2)
        page.set_rotation(rotation)
        return doc.tobytes()


def selection():
    return WiringSelection.model_validate({
        "references": ["D1", "D2"],
        "routes": [
            {"sample": "L1", "kind": "Cable", "item": "Cat6 cable", "runs": ["R1"]},
            {"sample": "L2", "kind": "Conduit", "item": "PVC conduit", "runs": ["R2"]},
        ],
    })


class WiringTest(TestCase):
    def test_measurement_from_native_pdf(self):
        data = drawing()
        source = candidates(data)
        self.assertEqual(len(source.dimensions), 2, source.hints)
        rows, notes = measure(source, selection())
        self.assertEqual([(r.item, r.quantity) for r in rows], [("Cat6 cable", 40), ("PVC conduit", 20)], source.hints)
        self.assertTrue(notes)

    def test_rotated_page(self):
        rows, _ = measure(candidates(drawing(rotation=90)), selection())
        self.assertEqual([r.quantity for r in rows], [40, 20])

    def test_disconnected_runs_at_a_different_scale(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=500, height=330)
            page.draw_line((50, 40), (350, 40))
            page.insert_text((179, 32), "3000 cm")
            style = {"color": (.8, 0, .1), "dashes": "[4 2] 0"}
            page.draw_line((365, 70), (395, 70), **style)
            page.insert_text((401, 74), "Fiber cable")
            page.draw_line((60, 80), (160, 80), **style)
            page.draw_line((100, 140), (130, 180), **style)
            # Same-color border, excluded by the model. No connections inferred.
            page.draw_line((20, 320), (480, 320), **style)
            source = candidates(doc.tobytes())
        labels = WiringSelection.model_validate({
            "references": ["D1"],
            "routes": [{"sample": "L1", "kind": "Cable", "item": "Fiber cable", "runs": ["R1", "R2"]}],
        })
        rows, notes = measure(source, labels)
        self.assertEqual([r.quantity for r in rows], [15], source.hints)
        self.assertIn("Only one boundary", " ".join(notes))
        self.assertIn("excluded", " ".join(notes))

    def test_same_label_cannot_be_both_cable_and_conduit(self):
        source = candidates(drawing())
        source.samples["L1"] = (source.samples["L1"][0], "Type A")
        labels = selection()
        for route in labels.routes:
            route.sample, route.item, route.runs = "L1", "Type A", ["R1"]
        rows, notes = measure(source, labels)
        self.assertFalse(rows)
        self.assertIn("ambiguous", " ".join(notes))

    def test_unknown_references_do_not_create_lengths(self):
        labels = selection()
        labels.references = ["D99"]
        rows, notes = measure(candidates(drawing()), labels)
        self.assertEqual(rows, [])
        self.assertTrue(notes)

    def test_wrong_color_and_invented_labels_are_rejected(self):
        labels = selection()
        labels.routes[0].runs = ["R2"]
        labels.routes[1].item = "Unspecified conduit"
        rows, notes = measure(candidates(drawing()), labels)
        self.assertEqual(rows, [])
        self.assertTrue(notes)

    def test_conflicting_scales(self):
        rows, notes = measure(candidates(drawing("12 m")), selection())
        self.assertEqual(rows, [])
        self.assertIn("conflicting", " ".join(notes))

    def test_shared_path_and_explicit_cable_count(self):
        source = candidates(drawing())
        line, _ = source.samples["L1"]
        source.samples["L1"] = (line, "2 x Cat6 cable in PVC conduit")
        labels = selection()
        labels.routes[1].sample = "L1"
        labels.routes[1].runs = ["R1", "R1"]
        rows, _ = measure(source, labels)
        self.assertEqual([r.quantity for r in rows], [40, 20])
        self.assertEqual(material_spec("3 x 2.5 mm² cable", "Cable", "3 x 2.5 mm² cable")[1], 1)

    def test_ambiguous_legend(self):
        source = candidates(drawing())
        source.samples["L3"] = (source.samples["L1"][0], "Fiber cable")
        rows, notes = measure(source, selection())
        self.assertEqual([r.item for r in rows], ["PVC conduit"])
        self.assertIn("multiple legend", " ".join(notes))

    def test_color_between_two_legend_samples_is_ambiguous(self):
        source = candidates(drawing())
        line, _ = source.samples["L1"]
        source.samples["L3"] = (replace(line, color=(225, 0, 0)), "Fiber cable")
        source.runs["R1"] = [replace(segment, color=(240, 0, 0)) for segment in source.runs["R1"]]
        rows, notes = measure(source, selection())
        self.assertEqual([r.item for r in rows], ["PVC conduit"])
        self.assertIn("multiple legend", " ".join(notes))

    @patch("services.pdf_text.recognize", return_value=[])
    def test_missing_dimensions_and_unreadable_geometry(self, _ocr):
        with pymupdf.open() as doc:
            doc.new_page().draw_line((0, 0), (60, 60), color=(1, 0, 0))
            data = doc.tobytes()
        for content in (data, b"bad PDF"):
            source = candidates(content)
            self.assertFalse(source.hints)
            self.assertTrue(source.warnings)

    def test_split_boundary_in_millimeters(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=360, height=225)
            page.draw_line((50, 40), (135, 40))
            page.draw_line((195, 40), (280, 40))
            page.insert_text((139, 44), "11500 mm")
            page.draw_line((70, 100), (170, 100), color=(1, 0, 0))
            page.draw_line((190, 180), (215, 180), color=(1, 0, 0))
            page.insert_text((221, 184), "Cat6 cable")
            source = candidates(doc.tobytes())
        self.assertAlmostEqual(source.dimensions["D1"][2], .05)

    def test_crossing_diagonal_overlaps_and_different_weights(self):
        def edge(a, b):
            return Line(a, b, (255, 0, 0), False, 1)
        segments = [(edge((0, 0), (10, 10)), 1), (edge((15, 15), (5, 5)), 2),
                    (edge((10, 10), (0, 0)), 1), (edge((0, 10), (10, 0)), 1)]
        self.assertAlmostEqual(union_length(segments), 35 * math.sqrt(2))

    @patch("services.pdf_text.recognize", return_value=[])
    def test_scanned_pdf(self, _ocr):
        buf = BytesIO()
        Image.new("RGB", (100, 100)).save(buf, format="PNG")
        with pymupdf.open() as doc:
            page = doc.new_page()
            page.insert_image(page.rect, stream=buf.getvalue())
            self.assertIn("vector", " ".join(candidates(doc.tobytes()).warnings))

    @patch("services.bom_service.chat")
    def test_measurements_replace_model_length_before_summary(self, chat):
        labels = selection()
        labels.routes[0].item = "2 x Cat6 cable"
        result = {"observation": "Office plan.", "wiring": labels.model_dump(),
                  "placements": [{"category": text, "item": text, "location": "Reception"}
                                 for text in ("2 x Cat6 cable", "PVC conduit")],
                  "rows": [{"category": "Cable", "item": "Cat6", "quantity": 999, "unit": "m"},
                           {"category": "Sensors", "item": "Sensor", "quantity": 1, "unit": "pcs"}]}
        chat.side_effect = [json.dumps(result), "{}"]
        rows, summary = infer_materials(drawing(), "office.PDF", 1)
        self.assertCountEqual([r["quantity"] for r in rows], [40, 20, 1])
        self.assertIn("40 m of cable", summary)
        self.assertIn("20 m of conduit", summary)
        self.assertIn("Measurement notes", summary)
        self.assertIn("wiring", chat.call_args_list[0].kwargs["format"]["required"])
        self.assertEqual(json.loads(chat.call_args.args[2][1]["content"])["rows"], rows)

    def test_measurements_saved_and_exported_with_original_pdf(self):
        from config import settings

        fixture = test_cookie_auth.CookieAuthTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.assertEqual(fixture.login().status_code, 204)
        client, headers = fixture.client, fixture.headers
        project = client.post("/api/projects", headers=headers, json={"name": "Office"}).json()
        url = "/api/projects/" + project["id"] + "/floor-plan"
        original = drawing()
        with patch("services.floor_plan_service.validate_drawing", return_value=1):
            plan = client.post(url + "?filename=test.pdf", headers=headers, content=original).json()
        labels = selection()
        labels.routes[0].item = "2 x Cat6 cable"
        answer = {
            "observation": "Office wiring plan.", "wiring": labels.model_dump(), "rows": [],
            "placements": [{"category": name, "item": name, "location": room} for name, room in
                           [("Sensor", "Office"), ("PVC conduit", "Reception"), ("2 x Cat6 cable", "Reception")]],
        }
        with patch("services.bom_service.chat", side_effect=[json.dumps(answer), "{}"]):
            record = client.post(url + "/" + plan["id"] + "/bom", headers=headers)
        self.assertEqual(record.status_code, 200, record.text)
        path = "/api/boms/" + record.json()["id"]
        detail = client.get(path).json()
        self.assertCountEqual([(r["item"], r["quantity"], r["unit"]) for r in detail["rows"]],
                              [("Sensor", 1, "pcs"), ("Cat6 cable", 40, "m"), ("PVC conduit", 20, "m")])
        self.assertIn("Measurement notes", detail["summary"])
        self.assertTrue(detail["has_measurements"])
        measurements = client.get(path + "/export?format=json").json()
        self.assertEqual(measurements["status"], "verified")
        self.assertEqual(measurements["meters_per_unit"], .05)
        self.assertEqual(measurements["materials"][0]["digital_pathway"], 400)
        self.assertEqual(measurements["materials"][0]["digital_quantity"], 800)
        self.assertEqual(measurements["runs"]["R1"]["assignments"][0]["copies"], 2)
        report = client.get(path + "/export?format=pdf")
        with pymupdf.open(stream=report.content, filetype="pdf") as pdf:
            text = " ".join(page.get_text() for page in pdf)
            self.assertIn("Measurement notes", text)
            self.assertIn("Cat6 cable", text)
        [archive] = settings.drawing_storage_dir.glob("bom-references/*/*")
        self.assertEqual(archive.read_bytes(), original)
        [diagnostics] = settings.drawing_storage_dir.glob("measurements/*/*.json")
        self.assertEqual(client.delete(path, headers=headers).status_code, 204)
        self.assertFalse(diagnostics.exists())
        self.assertEqual(client.get(path + "/export?format=json").status_code, 404)
