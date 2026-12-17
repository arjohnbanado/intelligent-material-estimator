from io import BytesIO
from unittest import TestCase, mock

import httpx
import pymupdf
from PIL import Image

from schemas.floor_plan import SheetBlocks
from services.plan_validation import DrawingError, inspect_sheet, render_pdf_region, render_sheet, validate_drawing


class FloorPlanValidationTest(TestCase):
    def test_pdf_hairlines_remain_visible_and_renderer_state_is_restored(self):
        previous = pymupdf.TOOLS.show_aa_level()
        with pymupdf.open() as doc:
            page = doc.new_page(width=200, height=100)
            page.draw_line((20, 50), (180, 50), width=.1)
            original = page.get_drawings()
            pix = render_pdf_region(page, pymupdf.Matrix(1, 1))
            self.assertLess(min(pix.pixel(100, y)[0] for y in range(48, 53)), 160)
            self.assertEqual(page.get_drawings(), original)
            self.assertEqual(pymupdf.TOOLS.show_aa_level(), previous)
        broken = mock.Mock()
        broken.get_pixmap.side_effect = RuntimeError("render failed")
        with self.assertRaisesRegex(RuntimeError, "render failed"):
            render_pdf_region(broken, pymupdf.Matrix(1, 1))
        self.assertEqual(pymupdf.TOOLS.show_aa_level(), previous)

    def test_context_overflow_retries_with_larger_budget(self):
        import json

        budgets = []
        def respond(request):
            payload = json.loads(request.content)
            self.assertIs(payload["think"], False)
            self.assertGreaterEqual(payload["options"]["num_predict"], 142)  # Observed on the office sample.
            budgets.append(payload["options"]["num_ctx"])
            if len(budgets) == 1:
                return httpx.Response(400, json={"error": "request exceeds the available context size"})
            return httpx.Response(200, json={"message": {"content": '{"floor_plan":true,"legend":true}'}})

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            self.assertTrue(inspect_sheet(client, b"preview").legend)
        self.assertEqual(budgets, [4096, 8192])

    def test_review_failures_have_appropriate_status(self):
        cases = [
            (400, {"error": "request exceeds the available context size"}, 422, 2),
            (500, {"error": "runner unavailable"}, 503, 1),
            (200, {"message": {"content": "{}"}}, 503, 1),
            (200, {"done_reason": "length", "message": {"content": "", "thinking": "…"}}, 503, 1),
        ]
        for status, body, expected, attempts in cases:
            handler = mock.Mock(side_effect=lambda request: httpx.Response(status, json=body))
            with self.subTest(status=status), httpx.Client(transport=httpx.MockTransport(handler)) as client:
                with self.assertRaises(DrawingError) as raised:
                    inspect_sheet(client, b"preview")
                self.assertEqual(raised.exception.status, expected)
                self.assertEqual(handler.call_count, attempts)

    def test_raster_formats(self):
        for fmt in ("PNG", "JPEG", "WEBP"):
            with self.subTest(fmt=fmt):
                data = BytesIO()
                Image.new("RGB", (80, 40), "white").save(data, fmt)
                pages, preview = render_sheet(data.getvalue(), "plan." + fmt.lower(), 0, 40)
                self.assertEqual(pages, 1)
                self.assertEqual(Image.open(BytesIO(preview)).size, (40, 20))

    def test_invalid_files(self):
        for filename in ("video.mp4", "renamed.png", "invalid.pdf"):
            with self.subTest(filename=filename), self.assertRaises(DrawingError):
                validate_drawing(b"invalid contents", filename)

    @mock.patch("services.plan_validation.inspect_sheet")
    def test_required_blocks_across_pdf_pages(self, inspect):
        with pymupdf.open() as doc:
            doc.new_page()
            doc.new_page()
            data = doc.tobytes()
        inspect.side_effect = [SheetBlocks(floor_plan=True, legend=False), SheetBlocks(floor_plan=False, legend=True)]
        self.assertEqual(validate_drawing(data, "drawing.pdf"), 2)
        for floor, legend, missing in [(True, False, "symbol legend"), (False, True, "floor plan"),
                                       (False, False, "floor plan and symbol legend")]:
            with self.subTest(missing=missing), self.assertRaisesRegex(DrawingError, missing):
                inspect.side_effect = [SheetBlocks(floor_plan=floor, legend=legend)] * 2
                validate_drawing(data, "drawing.pdf")

class UploadRecoveryTest(TestCase):
    def setUp(self):
        from tests.test_cookie_auth import CookieAuthTest
        from uuid import uuid4

        fixture = CookieAuthTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.login()
        self.client = fixture.client
        self.headers = fixture.headers
        project = self.client.post("/api/projects", json={"name": "Upload recovery"}, headers=self.headers).json()
        self.plan = "/api/projects/" + project["id"] + "/floor-plan"
        self.url = self.plan + "/uploads/" + str(uuid4()) + "?filename=plan.png"

    def upload(self):
        return self.client.put(self.url, content=b"fixture", headers=self.headers)

    @mock.patch("services.floor_plan_service.validate_drawing", return_value=1)
    def test_retry_after_lost_response_and_after_removal(self, scan):
        self.assertEqual(self.upload().status_code, 204)
        first = self.client.get(self.plan).json()
        self.assertEqual(self.upload().status_code, 204)
        self.assertEqual(self.client.get(self.plan).json(), first)
        self.client.delete(self.plan + "/" + first["id"], headers=self.headers)
        self.assertEqual(self.upload().status_code, 204)
        self.assertIsNone(self.client.get(self.plan).json())
        scan.assert_called_once()

    @mock.patch("services.floor_plan_service.validate_drawing", side_effect=DrawingError("Missing legend"))
    def test_retry_recovers_original_validation_message(self, scan):
        first = self.upload()
        self.assertEqual(first.status_code, 422)
        self.assertEqual(self.upload().json(), first.json())
        scan.assert_called_once()

    @mock.patch("services.floor_plan_service.validate_drawing", side_effect=[DrawingError("Check interrupted", 503), 1])
    def test_new_attempt_can_recheck_same_file_after_service_failure(self, scan):
        from uuid import uuid4

        self.assertEqual(self.upload().status_code, 503)
        self.assertEqual(self.upload().status_code, 503)
        self.url = self.plan + "/uploads/" + str(uuid4()) + "?filename=plan.png"
        self.assertEqual(self.upload().status_code, 204)
        self.assertEqual(self.client.get(self.plan).json()["filename"], "plan.png")
        self.assertEqual(scan.call_count, 2)
