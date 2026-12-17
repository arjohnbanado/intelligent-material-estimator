"""Map scanned PDFs and image uploads into one upright source pixel space."""
from io import BytesIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import pymupdf
from PIL import Image

from services import pdf_text
from services.pdf_geometry import Geometry, Line
from services.plan_validation import pdf_lock, render_pdf_region, render_sheet


def read_raster(data: bytes, filename: str, scan: Geometry | None = None) -> Geometry:
    if scan:
        scale = scan.scan_scale
        with pdf_lock, pymupdf.open(stream=data, filetype="pdf") as doc:
            png = render_pdf_region(doc[0], pymupdf.Matrix(scale, scale)).tobytes("png")
    else:
        _, png = render_sheet(data, filename, 0, 40_000_000)
    with Image.open(BytesIO(png)) as image:
        size = image.size
    sheet = Geometry(size, [], [], [], space="pixel")
    if scan:
        sheet.labels = [pdf_text.Label(label.text, label.box * scale) for label in scan.labels]
    if min(size) < 32:
        return sheet
    try:
        with TemporaryDirectory(prefix="specplan-lines-") as folder:
            path = Path(folder)
            (path / "sheet.png").write_bytes(png)
            subprocess.run([str(pdf_text.PYTHON), str(pdf_text.WORKER / "raster.py"), folder],
                           check=True, timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for a, b, rgb, width in json.loads((path / "geometry.json").read_text(encoding="utf8")):
                if a != b:
                    sheet.lines.append(Line(tuple(a), tuple(b), tuple(rgb), False, width))
    except (OSError, subprocess.SubprocessError, ValueError):
        sheet.warnings.append("OpenCV could not resolve the raster linework. No route lengths were estimated.")
        return sheet
    if not any(line.colored for line in sheet.lines):
        return sheet
    # One PDF point per original pixel lets the existing lossless OCR tiler
    # return positions in the same pixel frame as the OpenCV centerlines.
    with pdf_lock, pymupdf.open() as wrapper:
        page = wrapper.new_page(width=size[0], height=size[1])
        page.insert_image(page.rect, stream=png)
        temporary = wrapper.tobytes()
    sheet.labels = pdf_text.supplement(temporary, sheet.labels, sheet.warnings)
    sheet.warnings.append("Pixel measurements approximate visible centerlines. Check breaks, crossings and obscured ends.")
    return sheet
