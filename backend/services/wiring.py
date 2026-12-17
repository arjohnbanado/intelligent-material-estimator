"""Measure the union of selected PDF strokes or raster centerlines."""
from collections import defaultdict
from dataclasses import dataclass, field
import json
import math
import re

from schemas.bom import MaterialRow
from schemas.wiring import RouteSelection, WiringSelection
from services import pdf_text
from services.calibration import calibrate
from services.raster_geometry import read_raster
from services.pdf_geometry import Geometry, Line, Point, legend_detail, legend_region, read_geometry, references


def is_route_item(row: MaterialRow) -> bool:
    return bool(re.fullmatch(r"(?:cables?|cabling|conduits?|wiring|wires?)", row.category, re.I)
                or re.search(r"\b(?:cables?|conduits?|wires?|pipes?)$", row.item, re.I)
                or re.search(r"\b(?:cables?|wires?)\s+(?:inside|in)\s+", row.item, re.I))


def is_linear(row: MaterialRow) -> bool:
    unit = row.unit.strip().casefold()
    return bool(re.fullmatch(r"(?:mm|cm|m|km|ft|in|yd|lm|lin\.?\s*ft|meters?|metres?|feet|foot|inches|yards?)", unit)
                or is_route_item(row))


def same_style(a: Line, b: Line) -> bool:
    return (a.dashed == b.dashed
            and (a.swatch or b.swatch or abs(a.width - b.width) <= max(.25, .30 * max(a.width, b.width)))
            and max(abs(x-y) for x, y in zip(a.color, b.color)) <= 24)


def connected_runs(lines: list[Line]) -> list[list[Line]]:
    # Connectivity only groups candidates for the vision model. Never fill gaps.
    parents = list(range(len(lines)))

    def root(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    nearby = defaultdict(list)
    for i, line in enumerate(lines):
        for point in (line.start, line.end):
            x, y = map(math.floor, point)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for j, other in nearby.get((x+dx, y+dy), ()):
                        if math.dist(point, other) <= .5 and same_style(line, lines[j]):
                            parents[root(i)] = root(j)
            nearby[x, y].append((i, point))
    groups = defaultdict(list)
    for i, line in enumerate(lines):
        groups[root(i)].append(line)
    return list(groups.values())


def sample_label(line: Line, sheet: Geometry) -> str | None:
    """A legend swatch sits beside its label on the same baseline."""
    axis = 0 if abs(line.start[1] - line.end[1]) <= .5 else 1
    across = 1 - axis
    if abs(line.start[across] - line.end[across]) > .5:
        return None
    left, right = sorted((line.start[axis], line.end[axis]))
    options = []
    for label in sheet.labels:
        box = label.box
        height = box[across+2] - box[across]
        gap = max(box[axis] - right, left - box[axis+2])
        dy = abs((box[across] + box[across+2])/2 - line.start[across])
        if (0 < height <= min(box.width, box.height) and line.length >= height
                and -1 <= gap <= 4 * height and dy <= height and len(label.text) <= 240):
            options.append((gap + dy, box[across], box[axis], height, label.text))
    if not options:
        return None
    best = min(options)
    # Combine a second aligned line only when the swatch is centered between them.
    for other in sorted(options)[1:]:
        upper, lower = sorted((best, other), key=lambda row: row[1])
        center = line.start[across]
        if (abs(upper[2] - lower[2]) < best[3] and
                upper[1] + .8 * upper[3] <= center <= lower[1] + .2 * lower[3]):
            return upper[4] + " " + lower[4]
    return best[4]


@dataclass
class Candidates:
    dimensions: dict[str, tuple[Line, str, float | None]] = field(default_factory=dict)
    samples: dict[str, tuple[Line, str]] = field(default_factory=dict)
    runs: dict[str, list[Line]] = field(default_factory=dict)
    hints: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    text: list = field(default_factory=list)
    ocr_dimensions: set[str] = field(default_factory=set)
    detail: bytes | None = None
    key_bounds: tuple[float, float, float, float] | None = None
    labels: list[pdf_text.Label] = field(default_factory=list)
    space: str = "PDF point"
    report: dict = field(default_factory=dict)


def candidates(data: bytes, filename: str = "drawing.pdf") -> Candidates:
    result = Candidates()
    try:
        sheet = read_geometry(data) if filename.lower().endswith(".pdf") else read_raster(data, filename)
        if sheet.scan_scale:
            sheet = read_raster(data, filename, sheet)
        result.space = sheet.space
        result.warnings = sheet.warnings
        if sheet.needs_ocr:
            sheet.labels = pdf_text.supplement(data, sheet.labels, sheet.warnings)
        result.labels = sheet.labels
        result.report.update(coordinate_unit=sheet.space, drawing_size=sheet.size, status="unresolved")
        result.text = pdf_text.text_hints(sheet.labels, sheet.size, 1200)
        region = legend_region(sheet) if sheet.space == "PDF point" else None
        if region:
            result.detail = legend_detail(data, region)
            result.key_bounds = tuple(v / size for v, size in zip(region, sheet.size * 2))
        if len(result.text) < len(sheet.labels):
            sheet.warnings.append("Only a selection of the labels fit in the drawing review. Check for missing items.")
        # Normalise stroke direction before identifying legend samples.
        colored = {}
        for line in sheet.lines:
            if line.colored:
                a, b = sorted((line.start, line.end))
                colored[a, b, line.color, line.width, line.dashed] = line
        if len(colored) > 15000 or len(sheet.labels) > 5000:
            raise ValueError("Dense drawing")
        dimensions = references(sheet)
        result.dimensions = dimensions
        if any(l.confidence is not None for l in sheet.labels):
            native = Geometry(sheet.size, sheet.lines, [l for l in sheet.labels if l.confidence is None], [])
            known = set(references(native).values())
            result.ocr_dimensions = {key for key, entry in dimensions.items() if entry not in known}
        if not colored:
            result.warnings.append("No usable colored vector strokes or raster paths were found.")
            return result
        if not dimensions:
            result.warnings.append("No boundary line could be matched to a readable measurement.")

        def position(point: Point):
            return [round(100 * value / extent, 2) for value, extent in zip(point, sheet.size)]

        for ref, (line, text, _) in dimensions.items():
            result.hints[ref] = [text, position(line.start), position(line.end)]
        # A reconstructed dimension may span two strokes or extend past the
        # baseline to its ticks, so equality with the original line is insufficient.
        baselines = [line for line, _, _ in dimensions.values() if line.colored]

        def dimension_stroke(line):
            return any(same_style(line, ref) and all(
                math.dist(ref.start, p) + math.dist(p, ref.end) <= ref.length + .01
                for p in (line.start, line.end)) for ref in baselines)

        groups = connected_runs([line for line in colored.values() if not dimension_stroke(line)])
        routes = []
        for group in [[bar] for bar in sheet.swatches] + groups:
            line = group[0]
            inside = bool(region and line.start in region and line.end in region)
            label = sample_label(line, sheet) if len(group) == 1 and (not region or inside) else None
            if label:
                key = f"L{len(result.samples)+1}"
                result.samples[key] = (line, label)
                result.hints[key] = [label, line.color, position(line.start), position(line.end)]
            elif not line.swatch and not inside:
                routes.append(group)
        if len(result.samples) > 64:
            raise ValueError("Too many sample candidates")
        unmatched = defaultdict(float)
        for group in routes:
            line = group[0]
            if not any(same_style(line, sample) for sample, _ in result.samples.values()):
                unmatched[str(line.color)] += sum(s.length for s in group)
                continue
            points = [p for segment in group for p in (segment.start, segment.end)]
            low = tuple(map(min, zip(*points)))
            high = tuple(map(max, zip(*points)))
            key = f"R{len(result.runs)+1}"
            result.runs[key] = group
            result.hints[key] = [line.color, position(low), position(high)]
        if unmatched:
            result.report["unmatched_strokes_by_rgb"] = dict(unmatched)
            result.warnings.append("Colored strokes without a matching legend style were excluded.")
        if not result.samples or not result.runs:
            result.hints.clear()
            result.warnings.append("No colored route could be paired with a line sample beside a readable legend label.")
        elif len(result.hints) > 96 or len(json.dumps(result.hints, ensure_ascii=False)) > 4400:
            raise ValueError("Too many possible paths")
        return result
    except (RuntimeError, ValueError, TypeError, OverflowError, IndexError, ZeroDivisionError):
        result.hints.clear()
        result.warnings.append("The drawing geometry is too complex or unreadable. Route lengths were omitted.")
        return result


def union_length(segments: list[tuple[Line, int]]) -> float:
    """Project collinear edges onto their common axis and sweep interval ends."""
    axes = {}
    for line, copies in segments:
        a, b = sorted((line.start, line.end))
        ux, uy = (b[0]-a[0])/line.length, (b[1]-a[1])/line.length
        offset = a[1]*ux - a[0]*uy
        axis = (round(ux, 6), round(uy, 6), round(offset, 3))
        events = axes.setdefault(axis, [])
        events.append((a[0]*ux + a[1]*uy, copies, 1))
        events.append((b[0]*ux + b[1]*uy, copies, -1))
    length = 0.0
    for events in axes.values():
        active = defaultdict(int)
        previous = 0
        for at, copies, change in sorted(events):
            length += (at - previous) * max(active, default=0)
            active[copies] += change
            if not active[copies]:
                del active[copies]
            previous = at
    return length


def material_spec(label: str, kind: str, item: str) -> tuple[str, int] | None:
    """Keep cable counts tied to printed material names, never repeated strokes."""
    label = normalize_spec(label)
    item = normalize_spec(item)
    # Keep the full specification, even if the model only copied a short name.
    # Match within a single component of a combined cable / conduit label.
    parts = re.split(r"\s*[+;]\s*|,\s+|(?<!\d)\s+(?:in|inside)\s+", label, flags=re.I)
    matches = [part for part in parts if re.search(r"(?<!\w)" + re.escape(item) + r"(?!\w)", part, re.I)]
    if len(matches) != 1:
        return None
    item = matches[0]
    if kind == "Conduit":
        if re.search(r"\b(?:cables?|wires?)\b", item, re.I):
            return None
        return item, 1
    if re.search(r"\b(?:conduits?|pipes?)\b", item, re.I):
        return None
    # A leading count may be copied into the item by the vision model.
    # Numeric size specifications (e.g. 3 x 2.5 mm²) do not denote cable counts.
    prefix = r"(\d{1,3})\s*[x×]\s*(?=[A-Za-z])"
    count = re.match(prefix, item, re.I)
    if count:
        copies = int(count[1])
        return (item[count.end():], copies) if copies else None
    return item, 1


def normalize_spec(value: str) -> str:
    value = value.replace("”", '"').replace("″", '"')
    value = re.sub(r'(?<=\d)"(?=[A-Za-z])', '" ', value)
    return " ".join(value.split())


def explicit_routes(source: Candidates) -> WiringSelection | None:
    """A ruled two-part legend can describe both products without model arithmetic."""
    if not source.key_bounds or not source.hints or not source.runs:
        return None
    routes = []
    for sample, (line, label) in source.samples.items():
        runs = [key for key, segments in source.runs.items()
                if all(same_style(line, segment) for segment in segments)]
        if not runs:
            continue
        # Filled bars do not encode line weight. Ask the vision model to
        # disambiguate drawings that reuse a color across different styles.
        style = source.runs[runs[0]][0]
        if (not any(len(source.runs[key]) > 1 for key in runs)
                or any(not same_style(style, segment) for key in runs for segment in source.runs[key])):
            return None
        parts = re.split(r"\s+(?:inside|in)\s+", normalize_spec(label), flags=re.I)
        if (not line.swatch or len(parts) != 2 or len(label) > 240 or not re.search(r"\b(?:cables?|wires?)\b", parts[0], re.I)
                or not re.search(r"\b(?:pipes?|conduits?)\b", parts[1], re.I)):
            return None
        for kind, name in zip(("Cable", "Conduit"), parts):
            routes.append(RouteSelection(sample=sample, kind=kind, item=name, runs=runs))
    if routes and len(routes) <= 64:
        return WiringSelection(references=list(source.dimensions), routes=routes)
    return None


def measure(source: Candidates, selection: WiringSelection) -> tuple[list[MaterialRow], list[str]]:
    warnings = list(source.warnings)
    scale = calibrate(source, selection.references, warnings if source.runs else [])
    report = source.report
    report["geometry"] = "approximate pixel centerlines" if source.space == "pixel" else "PDF vector paths"
    report["legend"] = {key: {"label": label, "rgb": line.color, "start": line.start, "end": line.end}
                        for key, (line, label) in source.samples.items()}
    report["runs"] = {key: {"segments": [{"start": line.start, "end": line.end,
                                         "distance": line.length, "rgb": line.color,
                                         "width": line.width, "dashed": line.dashed} for line in group],
                            "assignments": []} for key, group in source.runs.items()}
    report["materials"] = []
    if source.runs and not selection.routes:
        warnings.append("No wiring paths could be confirmed from the legend.")
    materials = defaultdict(list)
    names = {}
    confirmed = set()
    # A slightly shifted color may fit two different samples, even when the
    # samples themselves are far enough apart to look distinct.
    compatible = {
        run: {key for key, (sample, _) in source.samples.items()
              if any(same_style(sample, segment) for segment in group)}
        for run, group in source.runs.items()
    }
    verified = []
    classifications = defaultdict(set)
    for route in selection.routes:
        sample = source.samples.get(route.sample)
        spec = material_spec(sample[1], route.kind, route.item) if sample else None
        if not spec or len(spec[0]) > 240:
            warnings.append("A wiring label could not be verified and was skipped.")
            continue
        name, copies = spec
        classifications[route.sample, name.casefold()].add(route.kind)
        verified.append((route, name, copies))
    for route, name, copies in verified:
        if len(classifications[route.sample, name.casefold()]) != 1:
            warnings.append(f"The legend classification for {name} was ambiguous and was skipped.")
            continue
        line, _ = source.samples[route.sample]
        matching = [key for key, (other, _) in source.samples.items() if same_style(line, other)]
        if len(matching) != 1:
            warnings.append(f"{route.item} was skipped because multiple legend entries use the same line style.")
            continue
        key = (route.kind, name.casefold())
        names[key] = name
        for run in dict.fromkeys(route.runs):
            group = source.runs.get(run)
            if not group or not all(same_style(line, segment) for segment in group):
                warnings.append(f"A path for {route.item} did not match the legend and was skipped.")
                continue
            if compatible[run] != {route.sample}:
                warnings.append(f"A path for {route.item} matched multiple legend entries and was skipped.")
                continue
            materials[key].extend((segment, copies) for segment in group)
            report["runs"][run]["assignments"].append(dict(sample=route.sample, kind=route.kind,
                                                          item=name, copies=copies))
            confirmed.add(run)
    if set(source.runs) - confirmed:
        for run in set(source.runs) - confirmed:
            report["runs"][run]["excluded"] = "No unambiguous material assignment was confirmed."
        warnings.append("Some colored lines could not be confirmed as wiring and were excluded. Check the drawing for missing runs.")
    assigned = {assignment["sample"] for run in report["runs"].values() for assignment in run["assignments"]}
    for key, sample in report["legend"].items():
        if key not in assigned:
            sample["excluded"] = ("No run was confirmed for this label." if any(key in ids for ids in compatible.values())
                                  else "No path with a matching style was detected.")
    rows = []
    for (kind, name), segments in materials.items():
        item = names[kind, name]
        digital = union_length(segments)
        pathway = union_length([(segment, 1) for segment, _ in segments])
        meters = round(digital * scale, 3) if scale else None
        report["materials"].append(dict(category=kind, item=item, digital_pathway=pathway,
                                        basis="explicit cable count" if any(n > 1 for _, n in segments) else "visible pathway",
                                        digital_quantity=digital, pathway_meters=pathway*scale if scale else None,
                                        quantity_meters=meters, status=report["status"]))
        if meters is None:
            warnings.append(f"{kind} · {item} — {pathway:.2f} {source.space}s of visible pathway.")
        elif meters > 0:
            unit = "m (provisional)" if report["status"] == "provisional" else "m"
            rows.append(MaterialRow(category=kind, item=item, quantity=meters, unit=unit))
        else:
            warnings.append(f"The measured path for {name} was too short to report.")
    if rows:
        warnings.append("Lengths cover visible paths only. Shared sections count once per material unless the legend states a cable count. Check additional parallel runs and vertical drops.")
    report["notes"] = list(dict.fromkeys(warnings))
    return rows, report["notes"]
