from uuid import UUID, uuid4
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from services import drawing_storage
from models.floor_plan import FloorPlan, FloorPlanUpload
from models.project import Project
from schemas.floor_plan import PlanInfo
from services.plan_validation import DrawingError, validate_drawing


def current_plan(db: Session, project_id: UUID) -> FloorPlan | None:
    return db.scalar(select(FloorPlan).where(FloorPlan.project_id == project_id))


def save_plan(db: Session, project_id: UUID, filename: str, data: bytes, pages: int) -> FloorPlan:
    plan_id = uuid4()
    key = drawing_storage.object_key("floor-plans", project_id, plan_id, filename)
    plan = FloorPlan(id=plan_id, project_id=project_id, filename=filename, pages=pages, storage_key=key)
    db.add(plan)
    db.flush()
    drawing_storage.write(key, data)
    return plan


def accept_plan(db: Session, project_id: UUID, filename: str, data: bytes) -> PlanInfo:
    if current_plan(db, project_id):
        raise DrawingError("Remove the current drawing before uploading another.", 409)
    db.rollback()  # Release the read transaction during local inference.
    pages = validate_drawing(data, filename)
    try:
        plan = save_plan(db, project_id, filename, data, pages)
        info = PlanInfo.model_validate(plan)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DrawingError("This project changed during validation. Refresh and try again.", 409) from exc
    return info

def resume_upload(db: Session, project_id: UUID, upload_id: UUID, filename: str, data: bytes):
    # Concurrent submissions of the same file wait for the original scan's result.
    # The receipt and accepted plan commit together, including after a client disconnect.
    if db.scalar(select(Project.id).where(Project.id == project_id).with_for_update()) is None:
        raise DrawingError("Project no longer exists.", 404)
    receipt = db.get(FloorPlanUpload, (project_id, upload_id))
    if receipt:
        if receipt.error:
            raise DrawingError(receipt.error, receipt.status)
        return
    try:
        if current_plan(db, project_id):
            raise DrawingError("Remove the current drawing before uploading another.", 409)
        pages = validate_drawing(data, filename)
        db.add(FloorPlanUpload(project_id=project_id, upload_id=upload_id, status=204))
        save_plan(db, project_id, filename, data, pages)
    except DrawingError as exc:
        db.add(FloorPlanUpload(project_id=project_id, upload_id=upload_id, status=exc.status, error=str(exc)))
        db.commit()
        raise
    db.commit()
