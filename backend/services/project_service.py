from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from services import drawing_storage
from models.floor_plan import FloorPlan
from models.project import Project
from schemas.project import ProjectCreate, ProjectResponse


def list_projects(db: Session, owner_id: UUID) -> Sequence[Project]:
    statement = select(Project).where(Project.owner_id == owner_id).order_by(
        Project.created_at.desc(), Project.id.desc()
    )
    return db.scalars(statement).all()


def create_project(db: Session, owner_id: UUID, data: ProjectCreate) -> Project:
    project = Project(owner_id=owner_id, name=data.name, site_address=data.site_address or None)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def get_project(db: Session, owner_id: UUID, project_id: UUID) -> Project | None:
    return db.scalar(select(Project).where(Project.owner_id == owner_id, Project.id == project_id))


def update_project(db: Session, owner_id: UUID, project_id: UUID, data: ProjectCreate) -> ProjectResponse | None:
    statement = (
        update(Project).where(Project.owner_id == owner_id, Project.id == project_id)
        .values(name=data.name, site_address=data.site_address or None).returning(Project)
    )
    project = db.scalar(statement)
    if project is None:
        return None
    result = ProjectResponse.model_validate(project)
    db.commit()
    return result


def delete_project(db: Session, owner_id: UUID, project_id: UUID) -> bool:
    project = db.scalar(select(Project).where(Project.owner_id == owner_id, Project.id == project_id).with_for_update())
    if project is None:
        return False
    key = db.scalar(delete(FloorPlan).where(FloorPlan.project_id == project_id).returning(FloorPlan.storage_key))
    db.delete(project)
    db.commit()
    if key:
        drawing_storage.discard(key)
    return True
