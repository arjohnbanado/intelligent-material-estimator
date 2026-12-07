from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class FloorPlan(Base):
    __tablename__ = "floor_plans"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), unique=True)
    filename: Mapped[str] = mapped_column(String(255))
    pages: Mapped[int]
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)

class FloorPlanUpload(Base):
    __tablename__ = "floor_plan_uploads"

    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    upload_id: Mapped[UUID] = mapped_column(primary_key=True)
    status: Mapped[int]
    error: Mapped[str | None] = mapped_column(Text)
