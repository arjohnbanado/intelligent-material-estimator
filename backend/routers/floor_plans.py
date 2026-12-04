from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from dependencies.auth import ActiveUser, Database, require_ui_request
from schemas.floor_plan import PlanInfo
from services import floor_plan_service, project_service
from services.plan_validation import DrawingError, MAX_BYTES, render_sheet

router = APIRouter(prefix="/api/projects/{project_id}/floor-plan", tags=["floor plans"])


def owned_project(project_id: UUID, db: Database, user: ActiveUser) -> UUID:
    if project_service.get_project(db, user.id, project_id) is None:
        raise HTTPException(404, "Project not found.")
    return project_id


OwnedProject = Annotated[UUID, Depends(owned_project)]


@router.get("", response_model=PlanInfo | None)
def plan_info(project: OwnedProject, db: Database, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return floor_plan_service.current_plan(db, project)


@router.post("", status_code=201, dependencies=[Depends(require_ui_request)])
async def upload(project: OwnedProject, db: Database, request: Request,
                 filename: Annotated[str, Query(min_length=1, max_length=255)]) -> PlanInfo:
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "File exceeds 20 MiB. Reduce its size and try again.")
        content.extend(chunk)
    if not content:
        raise HTTPException(422, "The selected file is empty.")
    try:
        return await run_in_threadpool(floor_plan_service.accept_plan, db, project, filename, bytes(content))
    except DrawingError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@router.get("/{plan_id}/pages/{page}")
def preview(project: OwnedProject, plan_id: UUID, page: int, db: Database):
    plan = floor_plan_service.current_plan(db, project)
    if plan is None or plan.id != plan_id or not 1 <= page <= plan.pages:
        raise HTTPException(404, "Drawing page not found.")
    try:
        _, image = render_sheet(plan.content, plan.filename, page - 1, 3200)
    except DrawingError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return Response(image, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.delete("/{plan_id}", status_code=204, dependencies=[Depends(require_ui_request)])
def remove(project: OwnedProject, plan_id: UUID, db: Database) -> Response:
    plan = floor_plan_service.current_plan(db, project)
    if plan is None or plan.id != plan_id:
        raise HTTPException(404, "Drawing no longer exists.")
    db.delete(plan)
    db.commit()
    return Response(status_code=204)
