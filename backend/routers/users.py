from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
from schemas.user import UserCreate, UserResponse
from services.auth_service import EmailAlreadyExistsError, register_user

router = APIRouter(prefix="/api/users", tags=["users"])


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, db: Annotated[Session, Depends(get_db)]) -> UserResponse:
    try:
        return UserResponse.model_validate(register_user(db, payload))
    except EmailAlreadyExistsError as exc:
        raise HTTPException(status_code=409, detail="Email already registered.") from exc
