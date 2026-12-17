"""Read small drawing annotations locally, in the same rotated point space as the vectors."""
from dataclasses import dataclass
import json
import logging
import math
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import pymupdf

from services.plan_validation import pdf_lock, render_pdf_region

logger = logging.getLogger(__name__)
WORKER = Path(__file__).resolve().parents[1] / "ocr"
PYTHON = WORKER / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
TILE_EDGE = 1536
OVERLAP = 224
MAX_PIXELS = 32_000_000
MAX_EDGE = 8500


@dataclass
class Label:
    text: str
    box: pymupdf.Rect
    confidence: float | None = None  # None denotes native PDF text.


@dataclass(frozen=True)
class Tile:
    pixels: pymupdf.IRect
    scale: float
    page: pymupdf.Rect

    def to_points(self, polygon) -> pymupdf.Rect | None:
        if len(polygon) != 4:
            return None
        points = []
        for x, y in polygon:
            if not (0 <= x <= self.pixels.width and 0 <= y <= self.pixels.height):
                return None
            points.append(((x + self.pixels.x0) / self.scale, (y + self.pixels.y0) / self.scale))
        xs, ys = zip(*points)
        box = pymupdf.Rect(min(xs), min(ys), max(xs), max(ys)) & self.page
        if box.is_empty:
            return None
        # Avoid reading half of a number cut off by an interior tile edge.
        for axis, coordinates in enumerate((xs, ys)):
            if min(coordinates) <= (self.pixels[axis] + 3) / self.scale and self.pixels[axis] > 0:
                return None
            if (max(coordinates) >= (self.pixels[axis+2] - 3) / self.scale and
                    self.pixels[axis+2] < self.page[axis+2] * self.scale):
                return None
        return box


def render_tiles(data: bytes, directory: Path) -> list[Tile]:
    """Rasterize clips directly from the PDF. Keep only one RGB tile in memory."""
    tiles = []
    with pdf_lock, pymupdf.open(stream=data, filetype="pdf") as doc:
        page = doc[0]
        bounds = page.rect
        scale = min(300 / 72, math.sqrt(MAX_PIXELS / bounds.get_area()),
                    MAX_EDGE / max(bounds.width, bounds.height))
        matrix = pymupdf.Matrix(scale, scale)
        size = (bounds * matrix).irect

        def starts(length):
            count = max(1, math.ceil((length - OVERLAP) / (TILE_EDGE - OVERLAP)))
            return [round(i * (length - TILE_EDGE) / max(1, count-1)) for i in range(count)]

        for y in starts(size.height):
            for x in starts(size.width):
                clip = pymupdf.Rect(x, y, x + TILE_EDGE, y + TILE_EDGE) / matrix
                pix = render_pdf_region(page, matrix, clip=clip, minimum_stroke=1.25)
                pix.save(str(directory / f"{len(tiles)}.png"))
                tiles.append(Tile(pymupdf.IRect(pix.irect), scale, bounds))
                del pix
    return tiles


def recognize(data: bytes) -> list[Label]:
    if not PYTHON.is_file():
        raise FileNotFoundError("OCR runtime unavailable")
    with TemporaryDirectory(prefix="specplan-") as folder:
        directory = Path(folder)
        tiles = render_tiles(data, directory)
        subprocess.run([str(PYTHON), str(WORKER / "worker.py"), folder],
                       timeout=420, check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        result = []
        with (directory / "labels.jsonl").open(encoding="utf-8") as records:
            for index, line in enumerate(records):
                if index >= 5000:
                    raise ValueError("Too many OCR regions")
                tile, text, score, polygon = json.loads(line)
                if not 0 <= tile < len(tiles) or not 0 <= score <= 1:
                    continue
                box = tiles[tile].to_points(polygon)
                text = " ".join(text.split())
                if box and 0 < len(text) <= 240:
                    result.append(Label(text, box, score))
        return result


def overlaps(a: pymupdf.Rect, b: pymupdf.Rect) -> bool:
    return ((a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1)
            and (a & b).get_area() > .55 * min(a.get_area(), b.get_area()))


def merge_labels(native: list[Label], detected: list[Label], warnings: list[str]) -> list[Label]:
    def normal(value):
        return "".join(value.split()).casefold()

    accepted = []
    disputed = set()
    rejected = 0
    for label in sorted(detected, key=lambda item: item.confidence, reverse=True):
        if any(overlaps(label.box, original.box) for original in native):
            continue
        # Two overlapping crops can independently confirm a printed fraction.
        # Do not relax the confidence threshold for scale references.
        if .88 <= label.confidence < .95 and re.search(r'\d+/\d+["”″]', label.text):
            adjacent = [other for other in detected if other is not label
                        and other.confidence >= .88 and overlaps(label.box, other.box)]
            if adjacent and all(normal(other.text) == normal(label.text) for other in adjacent):
                label = max([label, *adjacent], key=lambda row: len(row.text))
            else:
                rejected += 1
                continue
        elif label.confidence < (.95 if re.search(r"\d", label.text) else .88):
            rejected += 1
            continue
        duplicates = [i for i, other in enumerate(accepted) if overlaps(label.box, other.box)]
        if not duplicates:
            accepted.append(label)
        for i in duplicates:
            if normal(accepted[i].text) != normal(label.text):
                disputed.add(i)
    if disputed or rejected:
        warnings.append("Some labels were unclear or inconsistent and were excluded. Check small text against the drawing.")
    reliable = [label for i, label in enumerate(accepted) if i not in disputed]
    if not native and (not reliable or rejected > 2 * len(reliable)):
        warnings.append("The source text was difficult to read. A clearer vector PDF may improve recognition.")
    return native + reliable


def supplement(data: bytes, labels: list[Label], warnings: list[str]) -> list[Label]:
    try:
        return merge_labels(labels, recognize(data), warnings)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, IndexError, RuntimeError) as exc:
        logger.warning("Local drawing OCR failed (%s)", type(exc).__name__)
        warnings.append("Small-text recognition was unavailable. Check the legend and dimensions before using this estimate.")
        return labels


def text_hints(labels: list[Label], size: tuple[float, float], budget: int) -> list:
    """Bound the model context and keep positions alongside repeated device tags."""
    rows = []
    for label in labels:
        box = label.box
        x = round(50 * (box.x0 + box.x1) / size[0])
        y = round(50 * (box.y0 + box.y1) / size[1])
        rows.append([label.text, x, y])
    # Prefer descriptions and alphanumeric tags over bare numbers and punctuation.
    def priority(row):
        text, x, y = row
        letters = any(c.isalpha() for c in text)
        return (not letters, not any(c.isdigit() for c in text), y, x)

    rows.sort(key=priority)
    output = []
    for row in rows:
        cost = len(json.dumps(row, ensure_ascii=False)) + 2
        if cost <= budget:
            output.append(row)
            budget -= cost
    return output
