from uuid import UUID
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response

from dependencies.auth import ActiveUser, Database, require_ui_request
from schemas.bom import BomDetail, BomEntry, BomRename
from services import bom_service
from services import drawing_storage
from services.bom_export import export_report
from services.plan_validation import DrawingError, PREVIEW_EDGE, render_sheet

router = APIRouter(prefix="/api", tags=["bills of materials"])


@router.post("/projects/{project_id}/floor-plan/{plan_id}/bom", response_model=BomEntry,
             dependencies=[Depends(require_ui_request)])
def generate(project_id: UUID, plan_id: UUID, db: Database, user: ActiveUser):
    try:
        return bom_service.generate(db, user.id, project_id, plan_id)
    except DrawingError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@router.get("/boms", response_model=list[BomEntry])
def history(db: Database, user: ActiveUser, response: Response, project_id: UUID | None = None):
    response.headers["Cache-Control"] = "no-store"
    return bom_service.history(db, user.id, project_id)


@router.get("/boms/{bom_id}", response_model=BomDetail)
def detail(bom_id: UUID, db: Database, user: ActiveUser, response: Response):
    response.headers["Cache-Control"] = "no-store"
    bom = bom_service.find_bom(db, user.id, bom_id)
    if bom is None:
        raise HTTPException(404, "BOM not found.")
    report = BomDetail.model_validate(bom)
    report.has_measurements = drawing_storage.has_measurements(bom.storage_key)
    return report


@router.get("/boms/{bom_id}/export")
def export(bom_id: UUID, format: Literal["pdf", "png", "json"], db: Database, user: ActiveUser):
    bom = bom_service.find_bom(db, user.id, bom_id)
    if bom is None:
        raise HTTPException(404, "BOM not found.")
    if format == "json":
        try:
            data = drawing_storage.read(drawing_storage.measurement_key(bom.storage_key))
        except drawing_storage.StorageError as exc:
            raise HTTPException(404, "No measurement report is available for this estimate.") from exc
        return Response(data, media_type="application/json", headers={
            "Content-Disposition": 'attachment; filename="measurements.json"', "Cache-Control": "private, no-store",
        })
    try:
        report = BomDetail.model_validate(bom)
        source = drawing_storage.read(bom.storage_key)
        db.rollback()
        data, media, extension = export_report(report, source, format)
    except (drawing_storage.StorageError, DrawingError) as exc:
        raise HTTPException(409, "The reference drawing is unavailable. Please reopen the estimate and try again.") from exc
    filename = quote((report.display_name or report.filename) + " - BOM." + extension, safe="")
    return Response(data, media_type=media, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{filename}", "Cache-Control": "private, no-store",
    })


@router.patch("/boms/{bom_id}", response_model=BomEntry, dependencies=[Depends(require_ui_request)])
def rename(bom_id: UUID, data: BomRename, db: Database, user: ActiveUser):
    entry = bom_service.rename_bom(db, user.id, bom_id, data.display_name)
    if entry is None:
        raise HTTPException(404, "BOM not found.")
    return entry


@router.delete("/boms/{bom_id}", status_code=204, dependencies=[Depends(require_ui_request)])
def remove(bom_id: UUID, db: Database, user: ActiveUser):
    if not bom_service.delete_bom(db, user.id, bom_id):
        raise HTTPException(404, "BOM not found.")
    return Response(status_code=204)


@router.get("/boms/{bom_id}/pages/{page}")
def preview(bom_id: UUID, page: int, db: Database, user: ActiveUser, thumbnail: bool = False):
    bom = bom_service.find_bom(db, user.id, bom_id)
    if bom is None or not 1 <= page <= bom.pages:
        raise HTTPException(404, "Drawing page not found.")
    try:
        _, image = render_sheet(drawing_storage.read(bom.storage_key), bom.filename, page-1, 192 if thumbnail else PREVIEW_EDGE)
    except DrawingError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return Response(image, media_type="image/png", headers={"Cache-Control": "private, no-store"})
