from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]


class MaterialRow(BaseModel):
    category: Label
    item: Label
    quantity: float = Field(gt=0, allow_inf_nan=False, strict=True)
    unit: Label


class Placement(BaseModel):
    category: Label
    item: Label
    location: Label


class SheetMaterials(BaseModel):
    observation: str = Field(min_length=1, max_length=1000)
    placements: list[Placement]
    rows: list[MaterialRow]


class EquipmentGroup(BaseModel):
    category: Label
    item: Label
    locations: list[Label] = Field(min_length=1)


class KeyedSheet(BaseModel):
    observation: Label
    other_equipment: list[EquipmentGroup]
    rows: list[MaterialRow]

    def as_materials(self) -> SheetMaterials:
        return SheetMaterials(
            observation=self.observation,
            placements=[Placement(category=group.category, item=group.item, location=location)
                        for group in self.other_equipment for location in group.locations],
            rows=self.rows,
        )


class BomRename(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class BomEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    display_name: str | None
    project_name: str
    filename: str
    pages: int
    created_at: datetime


class BomDetail(BomEntry):
    rows: list[MaterialRow]
    summary: str
    has_measurements: bool = False
