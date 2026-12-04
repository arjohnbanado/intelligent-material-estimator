from uuid import UUID
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models.floor_plan import FloorPlan
from schemas.floor_plan import PlanInfo
from services.plan_validation import DrawingError, validate_drawing


def current_plan(db: Session, project_id: UUID) -> FloorPlan | None:
    return db.scalar(select(FloorPlan).where(FloorPlan.project_id == project_id))


def accept_plan(db: Session, project_id: UUID, filename: str, data: bytes) -> PlanInfo:
    if current_plan(db, project_id):
        raise DrawingError("Remove the current drawing before uploading another.", 409)
    db.rollback()  # Release the read transaction during local inference.
    pages = validate_drawing(data, filename)
    plan = FloorPlan(project_id=project_id, filename=filename, content=data, pages=pages)
    db.add(plan)
    try:
        db.flush()
        info = PlanInfo.model_validate(plan)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DrawingError("This project changed during validation. Refresh and try again.", 409) from exc
    return info
