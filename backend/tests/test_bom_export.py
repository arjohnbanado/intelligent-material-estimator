from datetime import datetime, timezone
from io import BytesIO
from unittest import TestCase
from uuid import uuid4

import pymupdf
from PIL import Image

from schemas.bom import BomDetail
from services.bom_export import export_report


class BomExportTest(TestCase):
    def test_pdf_and_png_share_all_report_pages(self):
        with pymupdf.open() as source:
            for title in ("Ground floor", "Upper floor"):
                source.new_page().insert_text((50, 50), title)
            drawing = source.tobytes()
        report = BomDetail(id=uuid4(), display_name="Office estimate", project_name="Sample",
                           filename="plan.pdf", pages=2, created_at=datetime.now(timezone.utc),
                           rows=[dict(category="Cameras", item="Dome camera", quantity=3, unit="pcs")],
                           summary="Three cameras.")
        pdf, _, _ = export_report(report, drawing, "pdf")
        png, _, _ = export_report(report, drawing, "png")
        with pymupdf.open(stream=pdf, filetype="pdf") as doc, Image.open(BytesIO(png)) as image:
            self.assertEqual(len(doc), 3)
            self.assertIn("Ground floor", doc[1].get_text())
            self.assertIn("Upper floor", doc[2].get_text())
            for label in ("Bill of Materials", "Dome camera", "AI summary", "Three cameras."):
                self.assertIn(label, doc[0].get_text())
            for page in doc:
                pix = page.get_pixmap(dpi=144)
                self.assertEqual(image.size, (pix.width, pix.height * len(doc)))
                crop = image.crop((0, page.number * pix.height, pix.width, (page.number + 1) * pix.height))
                self.assertEqual(crop.tobytes(), pix.samples)
