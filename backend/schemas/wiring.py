from typing import Literal

from pydantic import BaseModel, Field

from schemas.bom import Label


class RouteSelection(BaseModel):
    sample: Label
    kind: Literal["Cable", "Conduit"]
    item: Label
    runs: list[Label] = Field(min_length=1, max_length=128)


class WiringSelection(BaseModel):
    references: list[Label] = Field(max_length=32)
    routes: list[RouteSelection] = Field(max_length=64)
