"""Read visible PDF paths and associate printed dimensions with their boundaries."""
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field

import pymupdf

from services.plan_validation import PDF_DETAIL_EDGE, pdf_lock, render_pdf_region
from services.pdf_text import Label

Point = tuple[float, float]
RGB = tuple[int, int, int]


@dataclass(frozen=True)
class Line:
    start: Point
    end: Point
    color: RGB
    dashed: bool
    width: float
    swatch: bool = False

    @property
    def length(self):
        return math.dist(self.start, self.end)

    @property
    def colored(self):
        return max(self.color) - min(self.color) >= 20


@dataclass
class Geometry:
    size: Point
    lines: list[Line]
    labels: list[Label]
    warnings: list[str]
    swatches: list[Line] = field(default_factory=list)
    needs_ocr: bool = False
    space: str = "PDF point"
    scan_scale: float | None = None


def flatten_curve(a, b, c, d, depth=0):
    """Subdivide a cubic until control polygon and chord agree within 0.01 pt."""
    if depth >= 12 or math.dist(a, b) + math.dist(b, c) + math.dist(c, d) - math.dist(a, d) <= .01:
        yield a, d
        return
    ab, bc, cd = (a + b) / 2, (b + c) / 2, (c + d) / 2
    left, right = (ab + bc) / 2, (bc + cd) / 2
    middle = (left + right) / 2
    yield from flatten_curve(a, ab, left, middle, depth + 1)
    yield from flatten_curve(middle, right, cd, d, depth + 1)


def edges(items, rotation, colored):
    for item in items:
        if item[0] == "l":
            yield item[1] * rotation, item[2] * rotation
        elif colored and item[0] == "c":
            yield from flatten_curve(*(point * rotation for point in item[1:]))


def legend_region(sheet: Geometry) -> pymupdf.Rect | None:
    """Find a ruled key by its enclosed swatches or heading, anywhere on the page."""
    headings = [label.box for label in sheet.labels
                if re.search(r"\b(?:legend|symbol key)\b", label.text, re.I)]
    if not headings and len(sheet.swatches) < 2:
        return None
    # Parallel rules with common endpoints describe a possible table. Consider
    # both orientations so a rotated drawing uses the same point coordinates.
    rules = defaultdict(set)
    for line in sheet.lines:
        a, b = sorted((line.start, line.end))
        for axis in (0, 1):
            if abs(a[1-axis] - b[1-axis]) < .25 and line.length > 0:
                lo, hi = sorted((round(a[axis]), round(b[axis])))
                rules[axis, lo, hi].add(round(a[1-axis]))
    page_rect = pymupdf.Rect(0, 0, *sheet.size)
    tables = []
    for (axis, lo, hi), edges in rules.items():
        if len(edges) < 3:
            continue
        start, end = min(edges), max(edges)
        box = pymupdf.Rect(start, lo, end, hi) if axis else pymupdf.Rect(lo, start, hi, end)
        if box.is_empty or box.get_area() > page_rect.get_area() * .25:
            continue
        colors = {bar.color for bar in sheet.swatches if bar.start in box and bar.end in box}
        if len(colors) >= 2 or any(heading in box for heading in headings):
            tables.append((len(colors), box.get_area(), box))
    if not tables:
        return None
    box = max(tables, key=lambda entry: entry[:2])[2]
    margin = min(box.width, box.height) * .04
    return (box + (-margin, -margin, margin, margin)) & page_rect


def legend_detail(content: bytes, clip: pymupdf.Rect) -> bytes:
    scale = min(5, PDF_DETAIL_EDGE / max(clip.width, clip.height))
    with pdf_lock, pymupdf.open(stream=content, filetype="pdf") as doc:
        return render_pdf_region(doc[0], pymupdf.Matrix(scale, scale), clip=clip).tobytes("png")


def filled_swatch(path, rotation) -> Line | None:
    """CAD legends can use a solid bar to illustrate a thin stroke."""
    color = path.get("fill")
    if not color or len(color) != 3 or max(color) - min(color) < .08 or not path.get("fill_opacity"):
        return None
    items = path["items"]
    if not (len(items) == 1 and items[0][0] in ("re", "qu") or
            3 <= len(items) <= 4 and all(i[0] == "l" for i in items)):
        return None
    box = path["rect"] * rotation
    if box.is_empty or max(box.width, box.height) < 4 * min(box.width, box.height):
        return None
    if box.width >= box.height:
        y = (box.y0 + box.y1) / 2
        a, b = (box.x0, y), (box.x1, y)
    else:
        x = (box.x0 + box.x1) / 2
        a, b = (x, box.y0), (x, box.y1)
    return Line(a, b, tuple(round(c * 255) for c in color), False, 0, swatch=True)


def read_geometry(content: bytes) -> Geometry:
    with pdf_lock, pymupdf.open(stream=content, filetype="pdf") as doc:
        if doc.needs_pass or len(doc) != 1:
            raise ValueError("Expected one accessible PDF sheet")
        page = doc[0]
        rotation = page.rotation_matrix
        bounds = page.rect
        labels = []
        for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]:
            for line in block.get("lines", []):
                text = "".join(span["text"] for span in line["spans"]).strip()
                if text and "\ufffd" not in text:
                    labels.append(Label(text, pymupdf.Rect(line["bbox"]) * rotation))
        lines = []
        swatches = []
        warnings = []
        paths = page.get_drawings()
        for path in paths:
            if path["type"] in ("f", "fs"):
                swatch = filled_swatch(path, rotation)
                if swatch:
                    swatches.append(swatch)
            color = path.get("color")
            if not color or len(color) != 3 or path.get("stroke_opacity") == 0:
                continue
            rgb = tuple(round(value * 255) for value in color)
            items = path["items"]
            # Closed/filled outlines and rectangles are commonly symbols or walls.
            if path["type"] != "s" or (path.get("closePath") and len(items) > 1):
                continue
            dashed = bool(re.search(r"\[\s*\d", path.get("dashes") or ""))
            if (len(items) > 2 and all(i[0] in ("c", "l") for i in items)
                    and math.dist(items[0][1], items[-1][-1]) < .01):
                continue
            for a, b in edges(items, rotation, max(rgb)-min(rgb) >= 20):
                if not all(math.isfinite(v) for v in (*a, *b)):
                    continue
                if min(a.x, b.x, a.y, b.y) < 0 or max(a.x, b.x) > bounds.width or max(a.y, b.y) > bounds.height:
                    continue
                segment = Line(tuple(a), tuple(b), rgb, dashed, path["width"] or 0)
                if segment.length > 0.01:
                    lines.append(segment)
                if len(lines) > 50000:
                    raise ValueError("Too many vector segments")
        if len(swatches) > 2000:
            warnings.append("Too many colored shapes to verify the legend bars. Only line samples were considered.")
            swatches.clear()
        # Text may be outlined, rasterized, or mixed with selectable labels.
        needs_ocr = not labels or bool(page.get_images()) or len(paths) > 500
        result = Geometry((bounds.width, bounds.height), lines, labels, warnings, swatches, needs_ocr)
        if not any(line.colored for line in lines):
            for image in page.get_image_info():
                box = pymupdf.Rect(image["bbox"]) * rotation
                pixels = image["width"] * image["height"]
                if box.get_area() >= .65 * bounds.get_area() and pixels > 0:
                    result.scan_scale = math.sqrt(min(pixels / box.get_area(), 16_000_000 / bounds.get_area()))
                    break
        return result


UNITS = {"m": 1, "cm": .01, "mm": .001, "ft": .3048, "'": .3048, "in": .0254, '"': .0254}
UNIT = r"""(mm|cm|m|ft|in|'|"|(?:milli|centi)?met(?:er|re)s?|feet|foot|inch(?:es)?)"""
DIMENSION = re.compile(r"(\d+(?:\.\d+)?)\s*" + UNIT, re.I)
UNIT_NOTE = re.compile(
    r"\b(?:(?:all\s+)?(?:linear\s+)?(?:dimensions|measurements|dims\.?)\s*(?:(?:are\s+)?in\s+|[:=]\s*)"
    r"|(?:drawing\s+|linear\s+)?units?\s*(?:[:=]\s*|(?:are\s+)?in\s+|are\s+|\s+))" + UNIT + r"(?=\W|$)", re.I)
FEET_INCHES = re.compile(r"""(\d+)\s*(?:ft|')\s*-?\s*(\d+(?:\.\d+)?)\s*(?:in|")""", re.I)


def unit_name(unit: str) -> str:
    unit = unit.lower()
    if unit in UNITS:
        return unit
    return {"mi": "mm", "ce": "cm", "me": "m", "fe": "ft", "fo": "ft", "in": "in"}[unit[:2]]


def dimension_line(label: Label, lines: list[Line]) -> Line | None:
    """Match centered text to a nearby horizontal/vertical dimension baseline."""
    box = label.box
    center = ((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2)
    height = min(box.width, box.height)
    matches = []
    # CAD exports often interrupt a baseline to leave space for its value.
    halves = {}
    for line in lines:
        a, b = line.start, line.end
        axis = 0 if abs(a[1] - b[1]) < .5 else 1
        across = 1 - axis
        if abs(a[across] - b[across]) > .5 or line.length < 2 * height:
            continue
        offset = abs(center[across] - a[across])
        error = abs(center[axis] - (a[axis] + b[axis]) / 2)
        if offset <= 2 * height and error <= max(height, .04 * line.length):
            matches.append((offset + error, line))
        if offset > height / 2:
            continue
        left, right = sorted((a, b), key=lambda p: p[axis])
        side = None
        if abs(right[axis] - box[axis]) <= height and right[axis] < center[axis]:
            side = 0
        elif abs(left[axis] - box[axis + 2]) <= height and left[axis] > center[axis]:
            side = 1
        if side is not None:
            key = (axis, round(a[across], 2), line.color, line.width)
            halves.setdefault(key, [set(), set()])[side].add((left, right)[side])
    for (axis, coordinate, color, width), (before, after) in halves.items():
        if len(before) == len(after) == 1:
            span = Line(before.pop(), after.pop(), color, False, width)
            error = abs(center[axis] - (span.start[axis] + span.end[axis]) / 2)
            if error <= max(height, .04 * span.length):
                matches.append((error + abs(center[1-axis] - coordinate), span))
    if not matches:
        return None
    matches.sort(key=lambda pair: pair[0])
    score, best = matches[0]
    for other_score, candidate in matches[1:]:
        if other_score <= score + height / 2 and abs(candidate.length - best.length) > best.length * .01:
            return None
    # Some CAD exporters leave gaps around dimension ticks. Require witnesses
    # at BOTH ends before extending a baseline. Never extend wiring paths.
    axis = 0 if abs(best.start[1] - best.end[1]) < .5 else 1
    across = 1 - axis
    start, end = sorted((best.start, best.end), key=lambda p: p[axis])
    marks = [set(), set()]
    for line in lines:
        a, b = line.start, line.end
        if (line.color != best.color or abs(a[axis] - b[axis]) > .5 or
                line.length < height * .8 or
                not min(a[across], b[across]) <= start[across] <= max(a[across], b[across])):
            continue
        for side, point in enumerate((start, end)):
            gap = (a[axis] - point[axis]) * (1 if side else -1)
            if -.5 <= gap <= min(height * .65, best.length * .12):
                marks[side].add(round(a[axis], 3))
    if all(marks):
        # Adjacent chained dimensions can have another witness just beyond
        # the real endpoint. Use the first intersection at each end.
        values = (max(marks[0]), min(marks[1]))
        points = [(v, start[across]) if axis == 0 else (start[across], v) for v in values]
        return Line(*points, best.color, best.dashed, best.width)
    return best


def references(sheet: Geometry) -> dict[str, tuple[Line, str, float | None]]:
    result = {}
    attempted = 0
    for label in sheet.labels:
        text = label.text.replace("′", "'").replace("″", '"').replace("’", "'").replace("”", '"')
        if re.fullmatch(r"\d+,\d{1,2}\s*(?:mm|cm|m|ft|in)?", text, re.I):
            text = text.replace(",", ".")
        if re.fullmatch(r"\d{1,3}(?:[, ]\d{3})+(?:\.\d+)?\s*(?:mm|cm|m|ft|in)?", text, re.I):
            text = re.sub(r"(?<=\d)[, ](?=\d)", "", text)
        if match := DIMENSION.fullmatch(text):
            meters = float(match[1]) * UNITS[unit_name(match[2])]
        elif (match := FEET_INCHES.fullmatch(text)) and float(match[2]) < 12:
            meters = float(match[1]) * UNITS["ft"] + float(match[2]) * UNITS["in"]
        elif re.fullmatch(r"\d+(?:\.\d+)?", text) and 0 < float(text) < math.inf:
            meters = None
        else:
            continue
        attempted += 1
        if attempted > 128:
            raise ValueError("Too many dimension annotations")
        if meters is not None and not 0 < meters < math.inf:
            continue
        line = dimension_line(label, sheet.lines)
        if line:
            result[f"D{len(result)+1}"] = (line, text, meters / line.length if meters else None)
        if len(result) > 32:
            raise ValueError("Too many dimension candidates")
    return result
