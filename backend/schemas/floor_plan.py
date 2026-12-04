from uuid import UUID
from pydantic import BaseModel, ConfigDict, StrictBool


class PlanInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    filename: str
    pages: int


class SheetBlocks(BaseModel):
    floor_plan: StrictBool
    legend: StrictBool
