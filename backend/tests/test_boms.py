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
        self.generate = self.url + "/" + plan["id"] + "/bom"

    def test_empty_result_archived_and_retry_idempotent(self):
        with patch("services.bom_service.infer_materials", return_value=([], "Office plan with a legend.")) as infer:
            result = self.client.post(self.generate, headers=self.headers)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(self.client.post(self.generate, headers=self.headers).json(), result.json())
            infer.assert_called_once()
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
