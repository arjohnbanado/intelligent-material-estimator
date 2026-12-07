import base64
import json
from decimal import Decimal
from uuid import UUID

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from models.bom import Bom
from models.floor_plan import FloorPlan
from models.project import Project
from prompts.drawings import EXTRACT_MATERIALS, SUMMARIZE_BOM
from schemas.bom import MaterialRow, SheetMaterials
from services.plan_validation import DrawingError, render_sheet, vision_slot


def infer_materials(content: bytes, filename: str, pages: int):
    materials: dict[tuple[str, ...], MaterialRow] = {}
    observations = []
    with httpx.Client(timeout=httpx.Timeout(300, connect=5), trust_env=False) as client:
        def chat(model, messages, **options):
            try:
                response = client.post("http://localhost:11434/api/chat", json={
                    "model": model, "messages": messages, "stream": False,
                    "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 2048}, **options,
                })
                response.raise_for_status()
                result = response.json()["message"]["content"]
                if not isinstance(result, str) or not result.strip() or response.json().get("done_reason") == "length":
                    raise ValueError("Incomplete model response")
                return result.strip()
            except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
                raise DrawingError(f"Generation could not finish with {model}. Check Ollama and retry.", 503) from exc

        for index in range(pages):
            _, image = render_sheet(content, filename, index, 1280)
            answer = chat("qwen2.5vl:3b", [
                {"role": "system", "content": EXTRACT_MATERIALS},
                {"role": "user", "content": f"Sheet {index+1} of {pages}. Earlier sheet observations: " + json.dumps(observations),
                 "images": [base64.b64encode(image).decode("ascii")]},
            ], format=SheetMaterials.model_json_schema())
            try:
                sheet = SheetMaterials.model_validate_json(answer)
            except ValueError as exc:
                raise DrawingError("The model returned an incomplete equipment list. Please retry.", 503) from exc
            observations.append(sheet.observation)
            for row in sheet.rows:
                key = (row.category.casefold(), row.item.casefold(), row.unit.casefold())
                if key in materials:
                    row.quantity = float(Decimal(str(materials[key].quantity)) + Decimal(str(row.quantity)))
                materials[key] = row
        rows = [row.model_dump() for row in materials.values()]
        summary = chat("qwen2.5:3b", [
            {"role": "system", "content": SUMMARIZE_BOM},
            {"role": "user", "content": json.dumps({"observations": observations, "rows": rows})},
        ])
        return rows, summary


def history(db: Session, owner_id: UUID, project_id: UUID | None = None):
    query = select(Bom).where(Bom.owner_id == owner_id)
    if project_id is not None:
        query = query.where(Bom.project_id == project_id)
    return db.scalars(query.order_by(Bom.created_at.desc(), Bom.id.desc())).all()


def find_bom(db: Session, owner_id: UUID, bom_id: UUID):
    return db.scalar(select(Bom).where(Bom.id == bom_id, Bom.owner_id == owner_id))


def generate(db: Session, owner_id: UUID, project_id: UUID, plan_id: UUID) -> Bom:
    existing = find_bom(db, owner_id, plan_id)
    if existing and existing.project_id == project_id:
        return existing
    record = db.execute(select(FloorPlan, Project.name).join(Project).where(
        FloorPlan.id == plan_id, Project.id == project_id, Project.owner_id == owner_id)).one_or_none()
    if record is None:
        raise DrawingError("This drawing is unavailable. Refresh the project.", 404)
    plan, project_name = record
    content, filename, pages = plan.content, plan.filename, plan.pages
    db.rollback()
    if not vision_slot.acquire(blocking=False):
        raise DrawingError("The local AI is busy. Please retry shortly.", 429)
    try:
        rows, summary = infer_materials(content, filename, pages)
        removed = db.scalar(delete(FloorPlan).where(FloorPlan.id == plan_id, FloorPlan.project_id == project_id)
                            .returning(FloorPlan.id))
        if removed is None:
            existing = find_bom(db, owner_id, plan_id)
            if existing:
                return existing
            raise DrawingError("The drawing changed during generation. Refresh the project.", 409)
        bom = Bom(id=plan_id, project_id=project_id, owner_id=owner_id, project_name=project_name,
                  filename=filename, pages=pages, content=content, rows=rows, summary=summary)
        db.add(bom)
        db.commit()
        return bom
    finally:
        vision_slot.release()
