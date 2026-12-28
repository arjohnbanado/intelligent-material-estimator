import base64
import json
from decimal import Decimal
from uuid import UUID

import httpx
from services.ai_status import SUMMARY_MODEL, VISION_MODEL
from services.bom_inference import chat
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from services import drawing_storage, wiring
from services.symbol_counts import color_key
from models.bom import Bom
from models.floor_plan import FloorPlan
from models.project import Project
from prompts.drawings import COLOR_KEY_INSTRUCTIONS, EXTRACT_MATERIALS, MATCHED_LEGEND, PDF_LABELS, SUMMARIZE_BOM, WIRING
from schemas.bom import BomEntry, KeyedSheet, MaterialRow, SheetMaterials
from schemas.wiring import WiringSelection
from services.plan_validation import DrawingError, PDF_ANALYSIS_EDGE, PDF_OVERVIEW_EDGE, render_sheet, svg_pdf, vision_slot


def quantity_label(quantity: float | Decimal, unit: str) -> str:
    number = format(Decimal(str(quantity)).normalize(), "f")
    return f"{number} {'pc' if quantity == 1 and unit == 'pcs' else unit}"


def select_summary(client: httpx.Client, messages: list, field: str, choices: list[str]) -> str:
    """A summary model outage must not discard a completed takeoff."""
    try:
        answer = chat(client, SUMMARY_MODEL, messages, format={
            "type": "object", "properties": {field: {"type": "string", "enum": choices}},
            "required": [field],
        })
        selected = json.loads(answer)[field]
        if selected in choices:
            return selected
    except (DrawingError, ValueError, TypeError, KeyError):
        pass
    return choices[0]


def infer_materials(content: bytes, filename: str, pages: int, *, diagnostics: dict | None = None):
    materials: dict[tuple[str, ...], MaterialRow] = {}
    observations = []
    warnings = []
    is_svg = filename.lower().endswith(".svg")
    if is_svg:
        content, filename = svg_pdf(content), "drawing.pdf"
    is_pdf = filename.lower().endswith(".pdf")
    paths = wiring.candidates(content, filename) if pages == 1 else None
    if is_svg and paths and paths.space == "PDF point":
        # A converted SVG has no dependable physical paper size for a 1:N ratio.
        paths.space = "SVG rendering unit"
    explicit = wiring.explicit_routes(paths) if paths else None
    if is_pdf and pages != 1:
        warnings.append("Automatic length measurement requires a single-sheet PDF.")
    edge = PDF_ANALYSIS_EDGE if is_pdf else 1280
    if paths and paths.detail:
        edge = PDF_OVERVIEW_EDGE
    with httpx.Client(trust_env=False) as client:
        for index in range(pages):
            _, image = render_sheet(content, filename, index, edge)
            # Resolve small marks locally, without sending this larger raster to Ollama.
            swatches = []
            if paths and paths.key_bounds:
                _, symbol_image = render_sheet(content, filename, index, 1700)
                swatches = color_key(symbol_image, paths.key_bounds)
            table_key = bool(swatches)
            if not swatches:
                swatches = color_key(image)
            locations = {f"key-{i}": swatch["count"] for i, swatch in enumerate(swatches, 1)}
            hints = {f"key-{i}": {k: swatch[k] for k in ("x", "y", "rgb")}
                     for i, swatch in enumerate(swatches, 1)}
            context = f"Sheet {index+1} of {pages}. Earlier sheet observations: " + json.dumps(observations)
            images = [image]
            if paths and paths.detail:
                images.append(paths.detail)
            if paths and (paths.text or paths.detail):
                labels = paths.text
                if table_key:
                    left, top, right, bottom = paths.key_bounds
                    labels = [row for row in labels
                              if left <= row[1]/100 <= right and top <= row[2]/100 <= bottom]
                label_prompt = "Legend text [text, x%, y%]:" if table_key else PDF_LABELS
                context += "\n" + label_prompt + "\n" + json.dumps(labels, ensure_ascii=False, separators=(",", ":"))
            if hints:
                context += "\nCandidate legend symbols (x/y percentages from upper left, RGB): " + json.dumps(hints)
                if not table_key:
                    context += "\n" + COLOR_KEY_INSTRUCTIONS
            schema = (KeyedSheet if table_key else SheetMaterials).model_json_schema()
            if paths and paths.hints and not explicit:
                context += "\n" + WIRING + "\n" + json.dumps(paths.hints, ensure_ascii=False)
                selection_schema = WiringSelection.model_json_schema()
                schema.setdefault("$defs", {}).update(selection_schema.pop("$defs"))
                schema["properties"]["wiring"] = selection_schema
                schema["required"].append("wiring")
            if swatches:
                label = {"type": "object", "properties": {
                    "equipment_family": {"type": "string", "description": "Shared functional group from the sheet, e.g. Cameras, Sensors or Lighting"},
                    "printed_device_name": {"type": "string", "description": "Device or type label beside the swatch. Exclude the color name."}},
                    "required": ["equipment_family", "printed_device_name"]}
                schema["properties"] = {"legend": {"type": "object", "properties": dict.fromkeys(hints, label),
                                                   "required": list(hints)}, **schema["properties"]}
                schema["required"].insert(0, "legend")
            answer = chat(client, VISION_MODEL, [
                {"role": "system", "content": MATCHED_LEGEND if table_key else EXTRACT_MATERIALS},
                {"role": "user", "content": context,
                 "images": [base64.b64encode(png).decode("ascii") for png in images]},
            ], format=schema)
            try:
                parsed = json.loads(answer)
                sheet = (KeyedSheet.model_validate(parsed).as_materials() if table_key
                         else SheetMaterials.model_validate(parsed))
                counted = []
                keyed_items = set()
                for symbol, quantity in locations.items():
                    label = parsed["legend"][symbol]
                    if table_key and not label["printed_device_name"].strip():
                        warnings.append("A symbol in the legend could not be identified. Review the drawing for missing equipment.")
                    if label["printed_device_name"].strip():
                        keyed_items.add((label["equipment_family"].strip().casefold(), label["printed_device_name"].strip().casefold()))
                        if quantity:
                            counted.append(MaterialRow(category=label["equipment_family"], item=label["printed_device_name"],
                                                       quantity=quantity, unit="pcs"))
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                raise DrawingError("The model returned an incomplete equipment list. Please retry.", 503) from exc
            observations.append(sheet.observation)
            lengths = []
            if paths:
                try:
                    selection = explicit or WiringSelection.model_validate(
                        parsed.get("wiring", {"references": [], "routes": []}))
                except ValueError:
                    selection = WiringSelection(references=[], routes=[])
                    warnings.append("The wiring review was incomplete. No unconfirmed runs were measured.")
                if paths.hints:
                    paths.report["selection"] = "explicit combined legend" if explicit else "vision model"
                else:
                    selection = WiringSelection(references=[], routes=[])
                lengths, notes = wiring.measure(paths, selection)
                keyed_items.update((row.category.casefold(), row.item.casefold()) for row in lengths)
                warnings.extend(notes)
            seen = set()
            for mark in sheet.placements:
                if (mark.category.casefold(), mark.item.casefold()) in keyed_items:
                    continue
                if table_key and any(mark.category.casefold() == item or mark.item.casefold() == item
                                     for _, item in keyed_items):
                    continue
                key = tuple(" ".join(value.casefold().split()) for value in
                            (mark.category, mark.item, mark.location))
                if key in seen:
                    continue
                seen.add(key)
                counted.append(MaterialRow(category=mark.category, item=mark.item, quantity=1, unit="pcs"))
            placed_items = keyed_items | {(row.category.casefold(), row.item.casefold()) for row in counted}
            for row in sheet.rows:
                if (row.category.casefold(), row.item.casefold()) in placed_items:
                    continue
                if wiring.is_linear(row):
                    warnings.append("An unverified length from the drawing was excluded.")
                    continue
                counted.append(row)
            for row in counted:
                if wiring.is_route_item(row):
                    warnings.append("An unverified wiring item was excluded from the equipment count.")
                    continue
                key = (row.category.casefold(), row.item.casefold(), row.unit.casefold())
                if key in materials:
                    row.quantity = float(Decimal(str(materials[key].quantity)) + Decimal(str(row.quantity)))
                materials[key] = row
            for row in lengths:
                materials[row.category.casefold(), row.item.casefold(), row.unit] = row
        rows = [row.model_dump() for row in materials.values()]
        messages = [
            {"role": "system", "content": SUMMARIZE_BOM},
            {"role": "user", "content": json.dumps({"rows": rows} if rows else {"rows": [], "observations": observations})},
        ]
        if rows:
            totals = {}
            for row in materials.values():
                unit = row.unit
                if unit.startswith("m") and row.category in ("Cable", "Conduit"):
                    unit += " of " + row.category.lower()
                totals[unit] = totals.get(unit, Decimal(0)) + Decimal(str(row.quantity))
            units = ", ".join(quantity_label(amount, unit) for unit, amount in totals.items())
            count = len(rows)
            overview = f"The estimate lists {count} material {'type' if count == 1 else 'types'} totaling {units}."
            groups = {}
            for row in materials.values():
                groups.setdefault(row.category.casefold(), []).append(row)
            facts = []
            singles = {}
            for group in groups.values():
                details = [f"{r.item} ({quantity_label(r.quantity, r.unit)})" for r in group]
                if len(group) == 1:
                    item = group[0]
                    singles.setdefault((item.quantity, item.unit), []).append(item.item)
                else:
                    family = group[0].category
                    if len({r.unit for r in group}) == 1:
                        subtotal = sum(Decimal(str(r.quantity)) for r in group)
                        family += f" totals {quantity_label(subtotal, group[0].unit)} and"
                    facts.append(f"{family} includes " + ", ".join(details[:4]) + ".")
            for (quantity, unit), names in singles.items():
                if len(names) == 1:
                    facts.append(f"The estimate calls for {names[0]} ({quantity_label(quantity, unit)}).")
                else:
                    facts.append(f"Items listed at {quantity_label(quantity, unit)} each include " + ", ".join(names[:4]) + ".")
            first = select_summary(client, messages, "summary", facts)
            summary = " ".join([overview, first, *[fact for fact in facts if fact != first][:2]])
        else:
            # An empty estimate has no item evidence. Keep its description grounded
            # in an actual sheet observation, even if the text model adds details.
            choices = list(dict.fromkeys(observations))
            observation = select_summary(client, messages, "observation", choices)
            summary = observation + (
                " To estimate materials, each item needs an identifiable symbol or label "
                "and a count or measurement with a unit."
            )
        if warnings:
            summary += "\n\nMeasurement notes\n" + "\n".join(dict.fromkeys(warnings))
        if diagnostics is not None:
            diagnostics.update(paths.report if paths else {"status": "unresolved"})
            diagnostics["notes"] = list(dict.fromkeys(warnings))
        return rows, summary


def history(db: Session, owner_id: UUID, project_id: UUID | None = None):
    query = select(Bom).where(Bom.owner_id == owner_id)
    if project_id is not None:
        query = query.where(Bom.project_id == project_id)
    return db.scalars(query.order_by(Bom.created_at.desc(), Bom.id.desc())).all()


def find_bom(db: Session, owner_id: UUID, bom_id: UUID):
    return db.scalar(select(Bom).where(Bom.id == bom_id, Bom.owner_id == owner_id))


def rename_bom(db: Session, owner_id: UUID, bom_id: UUID, name: str) -> BomEntry | None:
    bom = db.scalar(update(Bom).where(Bom.id == bom_id, Bom.owner_id == owner_id)
                    .values(display_name=name).returning(Bom))
    if bom is None:
        return None
    entry = BomEntry.model_validate(bom)
    db.commit()
    return entry


def delete_bom(db: Session, owner_id: UUID, bom_id: UUID) -> bool:
    key = db.scalar(delete(Bom).where(Bom.id == bom_id, Bom.owner_id == owner_id).returning(Bom.storage_key))
    if key is None:
        return False
    db.commit()
    drawing_storage.discard(key)
    drawing_storage.discard(drawing_storage.measurement_key(key))
    return True


def generate(db: Session, owner_id: UUID, project_id: UUID, plan_id: UUID) -> Bom:
    existing = find_bom(db, owner_id, plan_id)
    if existing and existing.project_id == project_id:
        return existing
    record = db.execute(select(FloorPlan, Project.name).join(Project).where(
        FloorPlan.id == plan_id, Project.id == project_id, Project.owner_id == owner_id)).one_or_none()
    if record is None:
        raise DrawingError("This drawing is unavailable. Refresh the project.", 404)
    plan, project_name = record
    source_key, filename, pages = plan.storage_key, plan.filename, plan.pages
    content = drawing_storage.read(source_key)
    db.rollback()
    if not vision_slot.acquire(blocking=False):
        raise DrawingError("The local AI is busy. Please retry shortly.", 429)
    try:
        diagnostics = {}
        rows, summary = infer_materials(content, filename, pages, diagnostics=diagnostics)
        removed = db.scalar(delete(FloorPlan).where(FloorPlan.id == plan_id, FloorPlan.project_id == project_id)
                            .returning(FloorPlan.id))
        if removed is None:
            existing = find_bom(db, owner_id, plan_id)
            if existing:
                return existing
            raise DrawingError("The drawing changed during generation. Refresh the project.", 409)
        archive_key = drawing_storage.object_key("bom-references", project_id, plan_id, filename)
        bom = Bom(id=plan_id, project_id=project_id, owner_id=owner_id, project_name=project_name,
                  filename=filename, pages=pages, storage_key=archive_key, rows=rows, summary=summary)
        db.add(bom)
        db.flush()
        drawing_storage.write(archive_key, content)
        if diagnostics:
            drawing_storage.write(drawing_storage.measurement_key(archive_key),
                                  json.dumps(diagnostics, indent=2, allow_nan=False).encode())
        db.commit()
        drawing_storage.discard(source_key)
        return bom
    finally:
        vision_slot.release()
