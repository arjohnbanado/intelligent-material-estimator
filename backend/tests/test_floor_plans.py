from io import BytesIO
from unittest import TestCase, mock

import pymupdf
from PIL import Image

from schemas.floor_plan import SheetBlocks
from services.plan_validation import DrawingError, render_sheet, validate_drawing


class FloorPlanValidationTest(TestCase):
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
