from pydantic import BaseModel


class SessionUser(BaseModel):
    name: str
