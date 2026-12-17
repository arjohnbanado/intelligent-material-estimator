from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from PIL import Image
from tests import test_cookie_auth
from services.plan_validation import DrawingError


class BomWorkflowTest(TestCase):
    def setUp(self):
        fixture = test_cookie_auth.CookieAuthTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.client = fixture.client
        self.headers = fixture.headers
        self.assertEqual(fixture.login().status_code, 204)
        project = self.client.post("/api/projects", headers=self.headers, json={"name": "Test site"}).json()
        self.project_history = "/api/boms?project_id=" + project["id"]
        self.url = "/api/projects/" + project["id"] + "/floor-plan"
        out = BytesIO()
        Image.new("RGB", (32, 24)).save(out, "PNG")
        with patch("services.floor_plan_service.validate_drawing", return_value=1):
            plan = self.client.post(self.url + "?filename=test.png", headers=self.headers, content=out.getvalue()).json()
        self.original = out.getvalue()
        self.generate = self.url + "/" + plan["id"] + "/bom"

    def test_empty_result_archived_and_retry_idempotent(self):
        with patch("services.bom_service.infer_materials", return_value=([], "Office plan with a legend.")) as infer:
            result = self.client.post(self.generate, headers=self.headers)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(self.client.post(self.generate, headers=self.headers).json(), result.json())
            infer.assert_called_once()
        from config import settings
        self.assertEqual(list(settings.drawing_storage_dir.glob("floor-plans/*/*")), [])
        [archive] = settings.drawing_storage_dir.glob("bom-references/*/*")
        self.assertEqual(archive.read_bytes(), self.original)
        self.assertIsNone(self.client.get(self.url).json())
        entry = result.json()
        self.assertEqual(self.client.get("/api/boms").json(), [entry])
        self.assertEqual(self.client.get(self.project_history).json(), [entry])
        another = self.client.post("/api/projects", headers=self.headers, json={"name": "Second site"}).json()
        self.assertEqual(self.client.get("/api/boms", params={"project_id": another["id"]}).json(), [])
        path = "/api/boms/" + entry["id"]
        self.assertEqual(self.client.get(path).json()["rows"], [])
        self.assertTrue(self.client.get(path + "/pages/1").content.startswith(b"\x89PNG"))
        other = {"email": "other@example.com", "password": "Example1!"}
        self.client.post("/api/users", json={**other, "company": "Other", "name": "Other"})
        self.client.post("/api/auth/login", headers=self.headers, json=other)
        self.assertEqual(self.client.get("/api/boms").json(), [])
        self.assertEqual(self.client.get(self.project_history).json(), [])
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get(path + "/pages/1").status_code, 404)

    def test_edit_name_and_delete_archived_drawing(self):
        from config import settings
        with patch("services.bom_service.infer_materials", return_value=([], "Original summary.")):
            record = self.client.post(self.generate, headers=self.headers).json()
        path = "/api/boms/" + record["id"]
        [archive] = settings.drawing_storage_dir.glob("bom-references/*/*")
        rename = {"display_name": "  West wing  "}
        self.assertEqual(self.client.patch(path, json=rename).status_code, 403)
        self.assertEqual(self.client.delete(path).status_code, 403)
        for invalid in ({"display_name": " "}, {**rename, "filename": "other.png"}, {**rename, "rows": []}):
            self.assertEqual(self.client.patch(path, headers=self.headers, json=invalid).status_code, 422)
        self.assertEqual(self.client.patch(path, headers=self.headers, json=rename).json()["display_name"], "West wing")
        detail = self.client.get(path).json()
        self.assertEqual(detail["filename"], record["filename"])
        self.assertEqual(detail["summary"], "Original summary.")
        self.assertEqual(archive.read_bytes(), self.original)

        other = {"email": "other@example.com", "password": "Example1!"}
        self.client.post("/api/users", json={**other, "name": "Other", "company": "Test"})
        self.client.post("/api/auth/login", headers=self.headers, json=other)
        self.assertEqual(self.client.patch(path, headers=self.headers, json=rename).status_code, 404)
        self.assertEqual(self.client.delete(path, headers=self.headers).status_code, 404)
        self.client.post("/api/auth/login", headers=self.headers, json={"email": "test@example.com", "password": "Example1!"})
        self.assertEqual(self.client.delete(path, headers=self.headers).status_code, 204)
        self.assertFalse(archive.exists())
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get(self.project_history).json(), [])

    def test_failure_preserves_source_and_retry_succeeds(self):
        with patch("services.bom_service.infer_materials", side_effect=DrawingError("Model unavailable", 503)):
            self.assertEqual(self.client.post(self.generate, headers=self.headers).status_code, 503)
        self.assertIsNotNone(self.client.get(self.url).json())
        self.assertEqual(self.client.get("/api/boms").json(), [])
        rows = [{"category": "Cameras", "item": "Dome camera", "quantity": 2, "unit": "pcs"}]
        with patch("services.bom_service.infer_materials", return_value=(rows, "Two cameras.")):
            entry = self.client.post(self.generate, headers=self.headers).json()
        detail = self.client.get("/api/boms/" + entry["id"]).json()
        self.assertEqual(detail["rows"], rows)
        self.assertEqual(detail["summary"], "Two cameras.")

class BomPromptTest(TestCase):
    @patch("services.bom_service.color_key", return_value=[])
    @patch("services.bom_service.render_sheet", return_value=(1, b"sheet"))
    @patch("services.bom_service.chat")
    def test_summary_timeout_preserves_verified_results(self, chat, _render, _colors):
        import json
        from services.bom_service import infer_materials

        item = dict(category="Sensors", item="Door sensor", quantity=3, unit="pcs")
        for rows, expected in [([item], "3 pcs"), ([], "Office plan.")]:
            with self.subTest(rows=rows):
                chat.side_effect = [json.dumps(dict(rows=rows, placements=[], observation="Office plan.")),
                                    DrawingError("Summary timed out", 503)]
                materials, summary = infer_materials(b"image", "office.png", 1)
                self.assertEqual(materials, rows)
                self.assertIn(expected, summary)
        chat.side_effect = DrawingError("Vision timed out", 503)
        with self.assertRaisesRegex(DrawingError, "Vision timed out"):
            infer_materials(b"image", "office.png", 1)

    @patch("services.bom_service.color_key", lambda _: [])
    @patch("services.bom_service.render_sheet", return_value=(1, b"sheet"))
    @patch("services.bom_service.chat")
    def test_summary_uses_only_row_evidence_or_a_supplied_observation(self, chat, _render):
        import json
        from services.bom_service import infer_materials

        observation = "The drawing shows a floor plan with a symbol key."
        row = {"category": "Intrusion detection", "item": "Motion detector", "quantity": 3, "unit": "pcs"}
        for rows in ([row], []):
            with self.subTest(populated=bool(rows)):
                placements = [
                    {"category": row["category"], "item": row["item"], "location": where}
                    for where in ("Lobby west wall", "Lobby east wall", "Office doorway", "Office doorway")
                ] if rows else []
                extraction = json.dumps({"placements": placements, "rows": rows, "observation": observation})
                summary = "The estimate lists three motion detectors." if rows else '{"observation":"A made-up device."}'
                chat.side_effect = [extraction, summary]
                _, result = infer_materials(b"file", "example.png", 1)
                payload = json.loads(chat.call_args.args[2][-1]["content"])
                if rows:
                    self.assertEqual(payload, {"rows": rows})
                    self.assertIn("3 pcs", result)
                else:
                    self.assertEqual(payload["observations"], [observation])
                    self.assertTrue(result.startswith(observation))
                    self.assertNotIn("made-up", result)
