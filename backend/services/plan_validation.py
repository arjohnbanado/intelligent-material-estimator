"""Decode drawing sheets locally and ask Ollama for structured visual evidence."""
import base64
import logging
import math
from io import BytesIO
from pathlib import Path
from threading import Lock, RLock
from xml.etree.ElementTree import ParseError

import httpx
import pymupdf
from PIL import Image, ImageOps

from schemas.floor_plan import SheetBlocks
from services.ai_status import OLLAMA_URL, VISION_MODEL
from services.svg import SvgError, prepare_svg
from prompts.drawings import VALIDATE_SHEET

MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 12
REVIEW_EDGE = 960
PDF_REVIEW_EDGE = 1024
# This first pass only checks for a plan and key. Keep the visual token
# budget low on CPU runners without reducing the later BOM or preview detail.
SVG_REVIEW_EDGE = 768
# Ollama encodes all images before the first response byte. Keep the combined
# overview and detail under the cost of the former single 1280px overview.
PDF_ANALYSIS_EDGE = 1152
PDF_OVERVIEW_EDGE = 896
PDF_DETAIL_EDGE = 640
PREVIEW_EDGE = 5600
MAX_PREVIEW_PIXELS = 18_000_000
FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}
pdf_lock = RLock()  # Report generation can render a drawing while holding this lock.
vision_slot = Lock()
logger = logging.getLogger(__name__)


class DrawingError(ValueError):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def render_pdf_region(page: pymupdf.Page, matrix: pymupdf.Matrix, *,
                      clip: pymupdf.Rect | None = None, minimum_stroke: float = 1.0) -> pymupdf.Pixmap:
    """Keep CAD hairlines visible in the raster without touching the source paths."""
    with pdf_lock:
        previous = pymupdf.TOOLS.show_aa_level()["graphics_min_line_width"]
        try:
            pymupdf.TOOLS.set_graphics_min_line_width(minimum_stroke)
            return page.get_pixmap(matrix=matrix, clip=clip, colorspace=pymupdf.csRGB, alpha=False)
        finally:
            pymupdf.TOOLS.set_graphics_min_line_width(previous)


def svg_pdf(data: bytes) -> bytes:
    """Create a one-page working copy. Storage always receives the original."""
    if not 0 < len(data) <= MAX_BYTES:
        raise DrawingError("Choose a non-empty SVG no larger than 20 MiB.")
    try:
        source = prepare_svg(data)
        with pdf_lock, pymupdf.open(stream=source, filetype="svg") as doc:
            bounds = doc[0].rect
            if bounds.is_empty or bounds.is_infinite or not 0 < bounds.get_area() <= 1e12:
                raise DrawingError("Choose an SVG with a valid drawing size.")
            return doc.convert_to_pdf()
    except DrawingError:
        raise
    except SvgError as exc:
        raise DrawingError(str(exc)) from exc
    except (ParseError, ValueError, RuntimeError, LookupError, OSError, ArithmeticError,
            Image.DecompressionBombError, SyntaxError) as exc:
        raise DrawingError("Couldn’t read this SVG. Export it again as a static SVG or PDF.") from exc


def render_sheet(data: bytes, filename: str, index: int, edge: int) -> tuple[int, bytes]:
    suffix = Path(filename).suffix.lower()
    try:
        if suffix == ".svg":
            data, suffix = svg_pdf(data), ".pdf"
        if suffix == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise DrawingError("The contents do not match a PDF file.")
            with pdf_lock, pymupdf.open(stream=data, filetype="pdf") as doc:
                if doc.needs_pass:
                    raise DrawingError("Remove the PDF password and try again.")
                count = len(doc)
                if not 1 <= count <= MAX_PAGES:
                    raise DrawingError(f"Choose a PDF with 1–{MAX_PAGES} pages.")
                page = doc[index]
                scale = min(edge / max(page.rect.width, page.rect.height),
                            math.sqrt(MAX_PREVIEW_PIXELS / page.rect.get_area()))
                # The browser shrinks the preview to fit its viewport. A wider
                # pixel floor there keeps sub-pixel lettering legible on zoom.
                stroke = 1.6 if edge == PREVIEW_EDGE else (0.5 if edge < 512 else 0.85)
                pix = render_pdf_region(page, pymupdf.Matrix(scale, scale), minimum_stroke=stroke)
                return count, pix.tobytes("png")
        if suffix not in FORMATS:
            raise DrawingError("Choose a PDF, SVG, PNG, JPG or WebP file.", 415)
        with Image.open(BytesIO(data), formats=[FORMATS[suffix]]) as source:
            if source.width * source.height > 40_000_000 or getattr(source, "is_animated", False):
                raise DrawingError("Choose a still drawing no larger than 40 megapixels.")
            source.thumbnail((edge, edge), Image.Resampling.LANCZOS)
            oriented = ImageOps.exif_transpose(source).convert("RGBA")
            sheet = Image.new("RGB", oriented.size, "white")
            sheet.paste(oriented, mask=oriented.getchannel("A"))
            output = BytesIO()
            sheet.save(output, format="PNG")
            return 1, output.getvalue()
    except DrawingError:
        raise
    except (ValueError, RuntimeError, OSError, ZeroDivisionError, Image.DecompressionBombError) as exc:
        raise DrawingError("Couldn’t read this drawing. Export it again as a PDF or image.") from exc


def inspect_sheet(client: httpx.Client, png: bytes) -> SheetBlocks:
    for context_size in (4096, 8192):
        payload = {
            "model": VISION_MODEL, "stream": False, "think": False, "format": SheetBlocks.model_json_schema(),
            # Some Ollama runners still spend generated tokens before emitting the JSON.
            "options": {"temperature": 0, "num_ctx": context_size, "num_predict": 512},
            "messages": [{"role": "user", "content": VALIDATE_SHEET, "images": [base64.b64encode(png).decode("ascii")]}],
        }
        try:
            response = client.post(f"{OLLAMA_URL}/chat", json=payload)
            if response.status_code == 400 and "exceeds the available context size" in response.text.lower():
                logger.warning("Drawing review exceeded the %d-token context", context_size)
                if context_size == 4096:
                    continue
                raise DrawingError("This drawing is too detailed to review in one image. Upload a copy focused on the floor plan and its symbol key.")
            response.raise_for_status()
            result = response.json()
            if isinstance(result, dict) and result.get("done_reason") == "length":
                logger.warning("Drawing review reached its output limit before completion")
                raise DrawingError("The drawing check ended early. Please try again.", 503)
            return SheetBlocks.model_validate_json(result["message"]["content"])
        except DrawingError:
            raise
        except httpx.TimeoutException as exc:
            logger.warning("Drawing review timed out (%s)", type(exc).__name__)
            raise DrawingError("Checking your drawing took longer than expected. Try again in a moment.", 503) from exc
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            logger.warning("Drawing review failed (%s, HTTP %s)", type(exc).__name__,
                           exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else
                           "unavailable" if isinstance(exc, httpx.RequestError) else "200")
            raise DrawingError("We couldn’t finish checking your drawing. Try again in a moment.", 503) from exc


def validate_drawing(data: bytes, filename: str) -> int:
    review_edge = {".pdf": PDF_REVIEW_EDGE, ".svg": SVG_REVIEW_EDGE}.get(Path(filename).suffix.lower(), REVIEW_EDGE)
    count, sheet = render_sheet(data, filename, 0, review_edge)
    if not vision_slot.acquire(blocking=False):
        raise DrawingError("Another drawing is being checked. Try again shortly.", 429)
    try:
        floor_plan = legend = False
        with httpx.Client(timeout=httpx.Timeout(600, connect=5), trust_env=False) as client:
            for i in range(count):
                if i:
                    _, sheet = render_sheet(data, filename, i, review_edge)
                blocks = inspect_sheet(client, sheet)
                floor_plan |= blocks.floor_plan
                legend |= blocks.legend
                if floor_plan and legend:
                    return count
        if floor_plan:
            raise DrawingError("We found the floor plan. Please choose a version with a readable symbol legend (the key that explains the symbols).")
        if legend:
            raise DrawingError("We found the symbol key. Please choose a drawing that also shows the floor plan so we can see the room layout.")
        raise DrawingError("We couldn’t find a floor plan and symbol legend in this file. Choose a drawing that shows the room layout and a key explaining its symbols.")
    finally:
        vision_slot.release()
