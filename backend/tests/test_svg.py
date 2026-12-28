import base64
from io import BytesIO
import json
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

import pymupdf
from PIL import Image

from config import settings
from schemas.floor_plan import SheetBlocks
from services.bom_service import infer_materials
from services.plan_validation import DrawingError, render_sheet, validate_drawing
from tests import test_cookie_auth

PLAN = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400">
<style>.wire {stroke:#2060dd;stroke-width:2;fill:none}</style>
<rect x="20" y="20" width="500" height="260" fill="none" stroke="black"/>
<path class="wire" d="M40 80 H240 V180 H360"/>
<text x="540" y="80">Legend</text>
<path class="wire" d="M540 110 H580"/>
<text x="590" y="114">Data cable</text>
<path d="M40 320 H440" stroke="black"/>
<text x="227" y="310">20 m</text></svg>"""


class SvgTest(TestCase):
    def test_paper_ratio_alone_cannot_calibrate_svg(self):
        data = PLAN.replace(b"20 m", b"Scale 1:100")
        answer = dict(observation="Office.", placements=[], rows=[], wiring=dict(
            references=[], routes=[dict(sample="L1", kind="Cable", item="Data cable", runs=["R1"])]))
        report = {}
        with patch("services.bom_service.chat", side_effect=[json.dumps(answer), "{}"]):
            rows, _ = infer_materials(data, "drawing.svg", 1, diagnostics=report)
        self.assertEqual(rows, [])
        self.assertEqual(report["status"], "unresolved")
        self.assertEqual(report["materials"][0]["digital_pathway"], 420)

    @patch("services.plan_validation.inspect_sheet")
    def test_rejected_before_vision(self, inspect):
        for data in (b"not XML", b"<html/>", b"<svg>", b"<!DOCTYPE svg><svg/>",
                     b"<svg onload='run()'/>", b"<svg><script/></svg>",
                     b"<svg><foreignObject/></svg>", b"<svg><image href='file:///picture.png'/></svg>",
                     b"<svg><use href='https://example.org/x.svg'/></svg>",
                     b"<svg><style>@import 'external.css'</style></svg>",
                     b"<svg><use id='a' href='#a'/></svg>",
                     b"<svg>" + b"<g>" * 70 + b"</g>" * 70 + b"</svg>"):
            with self.subTest(data=data[:60]), self.assertRaises(DrawingError) as raised:
                validate_drawing(data, "floor.svg")
            self.assertEqual(raised.exception.status, 422)
        inspect.assert_not_called()

    def test_local_symbol_and_embedded_image(self):
        image = BytesIO()
        Image.new("RGB", (10, 10), "red").save(image, format="PNG")
        data = b"""<svg xmlns:xlink="http://www.w3.org/1999/xlink" width="100" height="100">
          <defs><rect id="mark" width="20" height="20" fill="blue"/></defs>
          <use xlink:href="#mark" x="10" y="10"/>
          <image x="50" y="50" width="40" height="40" xlink:href="data:image/png;base64,""" + (
            base64.b64encode(image.getvalue()) + b'"/></svg>')
        _, png = render_sheet(data, "test.svg", 0, 100)
        with Image.open(BytesIO(png)) as result:
            self.assertEqual(result.getpixel((20, 20)), (0, 0, 255))
            self.assertEqual(result.getpixel((70, 70)), (255, 0, 0))

    def test_resumable_upload_to_bom_and_vector_export(self):
        fixture = test_cookie_auth.CookieAuthTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.assertEqual(fixture.login().status_code, 204)
        client, headers = fixture.client, fixture.headers
        project = client.post("/api/projects", headers=headers, json={"name": "Office"}).json()
        url = "/api/projects/" + project["id"] + "/floor-plan"
        with patch("services.plan_validation.inspect_sheet", return_value=SheetBlocks(
                floor_plan=True, legend=True)) as inspect:
            response = client.put(f"{url}/uploads/{uuid4()}?filename=office.SVG", headers=headers, content=PLAN)
            self.assertEqual(response.status_code, 204, response.text)
            self.assertTrue(inspect.call_args.args[1].startswith(b"\x89PNG"))
        plan = client.get(url).json()
        self.assertEqual(plan["pages"], 1)
        source = url + "/" + plan["id"]
        self.assertTrue(client.get(source + "/pages/1").content.startswith(b"\x89PNG"))
        answer = dict(observation="Office.", placements=[], rows=[], wiring=dict(
            references=["D1"], routes=[dict(sample="L1", kind="Cable", item="Data cable", runs=["R1"])]))
        with patch("services.bom_service.chat", side_effect=[json.dumps(answer), "{}"]) as chat:
            generated = client.post(source + "/bom", headers=headers)
            self.assertEqual(generated.status_code, 200, generated.text)
            self.assertIn("wiring", chat.call_args_list[0].kwargs["format"]["required"])
        bom = "/api/boms/" + generated.json()["id"]
        # (200 + 100 + 120) * 20 / 400 = 21 m. The legend line is excluded.
        self.assertEqual(client.get(bom).json()["rows"], [
            dict(category="Cable", item="Data cable", quantity=21, unit="m")])
        self.assertTrue(client.get(bom + "/pages/1?thumbnail=true").content.startswith(b"\x89PNG"))
        report = client.get(bom + "/export?format=json").json()
        self.assertEqual(report["coordinate_unit"], "SVG rendering unit")
        self.assertEqual(report["runs"]["R1"]["segments"][0]["rgb"], [32, 96, 221])
        with pymupdf.open(stream=client.get(bom + "/export?format=pdf").content, filetype="pdf") as pdf:
            self.assertIn("Data cable", pdf[-1].get_text())
        self.assertTrue(client.get(bom + "/export?format=png").content.startswith(b"\x89PNG"))
        [archive] = settings.drawing_storage_dir.glob("bom-references/*/*.svg")
        self.assertEqual(archive.read_bytes(), PLAN)
