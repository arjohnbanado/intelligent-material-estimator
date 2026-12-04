from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from database import get_db
from dependencies.auth import current_user, require_ui_request
from schemas.project import ProjectCreate, ProjectResponse
from services import project_service
from models.user import User

router = APIRouter(prefix="/api/projects", tags=["projects"])
Database = Annotated[Session, Depends(get_db)]
ActiveUser = Annotated[User, Depends(current_user)]


@router.get("", response_model=list[ProjectResponse])
def list_projects(db: Database, user: ActiveUser, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return project_service.list_projects(db, user.id)


@router.post("", status_code=201, response_model=ProjectResponse, dependencies=[Depends(require_ui_request)])
def create_project(data: ProjectCreate, db: Database, user: ActiveUser):
    return project_service.create_project(db, user.id, data)


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: UUID, db: Database, user: ActiveUser, response: Response):
    project = project_service.get_project(db, user.id, project_id)
    if project is None:
        raise HTTPException(404, "Project not found.")
    response.headers["Cache-Control"] = "no-store"
    return project


@router.put("/{project_id}", response_model=ProjectResponse, dependencies=[Depends(require_ui_request)])
def update_project(project_id: UUID, data: ProjectCreate, db: Database, user: ActiveUser):
    project = project_service.update_project(db, user.id, project_id, data)
    if project is None:
        raise HTTPException(404, "Project not found.")
    return project


@router.delete("/{project_id}", status_code=204, dependencies=[Depends(require_ui_request)])
def delete_project(project_id: UUID, db: Database, user: ActiveUser) -> Response:
    if not project_service.delete_project(db, user.id, project_id):
        raise HTTPException(404, "Project not found.")
    return Response(status_code=204)
