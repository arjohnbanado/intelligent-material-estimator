"""Resolve a drawing's physical scale independently of its installed paths."""
import math
import re
from statistics import median

from services.pdf_geometry import DIMENSION, UNIT, UNIT_NOTE, UNITS, unit_name

TOLERANCE = .02
RATIO = re.compile(r"(?:(?:drawing\s+)?scale\s*[:=]?\s*)?1\s*:\s*(\d+(?:\.\d+)?)", re.I)
AREA = re.compile(r"(?:\d|area)\s*[(]?\s*(sq\.?\s*m(?:eters?|etres?)?|m[²2]|sq\.?\s*ft|ft[²2])\b", re.I)


def evidence(labels):
    notes, areas, ratios = {}, {}, set()
    reliable = [label for label in labels if label.confidence is None or label.confidence >= .95]
    standalone = [label for label in reliable if re.fullmatch(UNIT, label.text, re.I)]
    for label in reliable:
        text = label.text.strip()
        # A title block may store the field name and value as separate text.
        if re.fullmatch(r"(?:(?:drawing|linear)\s+)?units?\s*[:=]?", text, re.I):
            box = label.box
            for value in standalone:
                other = value.box
                beside = (0 <= other.x0 - box.x1 <= 3 * box.height
                          and abs(other.y0 - box.y0) < .6 * box.height)
                below = (0 <= other.y0 - box.y1 <= 2 * box.height
                         and max(other.x0, box.x0) < min(other.x1, box.x1))
                if beside or below:
                    notes[unit_name(value.text)] = f"{text} {value.text}"
        for match in UNIT_NOTE.finditer(text):
            notes[unit_name(match[1])] = text
        if match := AREA.search(text):
            areas["ft" if "ft" in match[1].lower() else "m"] = text
        if match := RATIO.fullmatch(text):
            ratio = float(match[1])
            if math.isfinite(ratio) and ratio > 0:
                ratios.add(ratio)
    return notes, areas, ratios


def agrees(a, b):
    return max(a, b) <= min(a, b) * (1 + TOLERANCE)


def calibrate(source, selected, warnings):
    """Keep the digital measurements even if conversion cannot be defended."""
    report = source.report
    notes, areas, ratios = evidence(source.labels)
    report.update(coordinate_unit=source.space, origin="top left, x right, y down",
                  unit_notes=notes, area_labels=areas, printed_ratios=sorted(ratios),
                  references=[], status="unresolved", meters_per_unit=None)

    def unresolved(reason):
        report["reason"] = reason
        warnings.append(reason)
        return None

    keys = set(selected)
    explicit, bare = {}, {}
    for key, (line, text, scale) in source.dimensions.items():
        entry = dict(id=key, annotation=text, start=line.start, end=line.end,
                     distance=line.length, selected=key in keys, used=False, meters_per_unit=scale,
                     source="OCR" if key in source.ocr_dimensions else "native")
        report["references"].append(entry)
        if scale is None:
            bare[key] = float(text) / line.length
        else:
            explicit[key] = scale
            entry.update(unit_basis="annotation", reference_meters=scale * line.length)
            entry["unit"] = unit_name(match[2]) if (match := DIMENSION.fullmatch(text)) else "ft/in"
    if keys - source.dimensions.keys():
        return unresolved("An unknown boundary reference was selected. Only digital lengths are available.")
    if len(notes) > 1 or len(ratios) > 1:
        return unresolved("The drawing has conflicting unit or scale notes. Conversion to meters is unresolved.")
    if any(re.fullmatch(r"(?:scale\s*[:=]?\s*)?(?:not to scale|n\.?\s*t\.?\s*s\.?)", label.text, re.I)
           for label in source.labels):
        return unresolved("The drawing is marked not to scale. Only digital lengths are available.")
    # A printed paper ratio has no meaning for a screenshot with unknown DPI.
    printed = next(iter(ratios)) * .0254 / 72 if ratios and source.space == "PDF point" else None
    if not keys:
        if printed and not source.dimensions:
            reason = f"Assuming the PDF is at the intended print size for scale 1:{next(iter(ratios)):g}."
            report.update(status="provisional", reason=reason, meters_per_unit=printed)
            warnings.append("Provisional lengths. " + reason)
            return printed
        if bare and not notes and not explicit:
            return unresolved("Boundary numbers without a verified unit were detected, but no reference span was confirmed.")
        return unresolved("No reliable boundary references were identified. Conversion to meters is unresolved.")

    # Detail views may use their own units and scales. Compare references
    # selected for the installation plan, keeping other candidates for review.
    for entry in report["references"]:
        if not entry["selected"]:
            entry["excluded"] = "Not identified as a boundary reference for this plan."
            bare.pop(entry["id"], None)
            explicit.pop(entry["id"], None)

    def span(key):
        line = source.dimensions[key][0]
        return tuple(sorted((line.start, line.end)))

    # A single cropped OCR numeral is not a second scale. Never discard a
    # conflicting explicit annotation or a second cluster of measurements.
    if len(bare) >= 4:
        center = median(bare.values())
        outliers = [k for k in bare if not agrees(bare[k], center)]
        if len(outliers) == 1:
            key = outliers[0]
            good = [k for k in bare if k != key]
            if (key in source.ocr_dimensions and len({span(k) for k in good}) >= 3
                    and agrees(min(bare[k] for k in good), max(bare[k] for k in good))):
                reason = f"Excluded OCR reading {source.dimensions[key][1]} ({key}). It disagrees with {len(good)} other dimensions."
                warnings.append(reason)
                next(entry for entry in report["references"] if entry["id"] == key)["excluded"] = reason
                del bare[key]
    scales = dict(explicit)
    reason = "Units printed on boundary dimensions."
    assumed = None
    if bare:
        if notes:
            assumed = next(iter(notes))
            reason = "The drawing specifies “" + notes[assumed] + "”."
        elif explicit or printed:
            target = median(explicit.values()) if explicit else printed
            matches = [u for u in ("mm", "cm", "m", "ft", "in")
                       if all(agrees(raw * UNITS[u], target) for raw in bare.values())]
            if len(matches) == 1:
                assumed = matches[0]
                basis = "explicit boundary measurements" if explicit else "the printed scale"
                reason = f"Unlabeled dimensions fit {basis} when interpreted in {assumed}."
        elif (len(areas) == 1 and len({span(k) for k in bare}) >= 2 and
              sum("." in source.dimensions[k][1] for k in bare) >= 2):
            # Square units support a convention, never an explicit linear unit.
            assumed = next(iter(areas))
            reason = (f"Assuming {assumed} for the consistent decimal dimensions because the drawing "
                      f"labels floor area as “{areas[assumed]}”. Area units alone do not verify linear units.")
        if assumed:
            for entry in report["references"]:
                key = entry["id"]
                if key in bare:
                    scales[key] = bare[key] * UNITS[assumed]
                    entry.update(unit=assumed, meters_per_unit=scales[key],
                                 reference_meters=scales[key] * entry["distance"],
                                 unit_basis="drawing note" if notes else "inferred")
        else:
            return unresolved("Boundary numbers without a verified unit or sufficient supporting evidence. Only digital lengths are available.")

    if not scales or not keys.intersection(scales):
        return unresolved("The selected dimensions could not establish a common measurement unit.")
    if not agrees(min(scales.values()), max(scales.values())):
        return unresolved("Boundary measurements give conflicting scales. Only digital lengths are available.")
    accepted = {span(k): k for k in scales}
    if len(accepted) < 2:
        if source.ocr_dimensions.intersection(accepted.values()):
            return unresolved("A second independent dimension is needed to check the OCR scale.")
        warnings.append("Only one boundary measurement was available. Check the drawing scale before ordering.")
    # Longer baselines are less sensitive to rounding and tick placement.
    scale = sum(source.dimensions[k][0].length * scales[k] for k in accepted.values()) / sum(
        source.dimensions[k][0].length for k in accepted.values())
    if printed and not agrees(printed, scale):
        return unresolved("The printed scale conflicts with measured dimensions. Check the PDF print size.")
    inferred = bool(assumed and not notes)
    status = "provisional" if inferred else "verified"
    report.update(status=status, reason=reason, meters_per_unit=scale)
    for entry in report["references"]:
        entry["used"] = entry["id"] in accepted.values()
    warnings.append(f"{status.capitalize()} scale: {scale:.6g} m per {source.space}. {reason}")
    return scale
