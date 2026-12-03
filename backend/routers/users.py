from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from schemas.user import UserCreate, UserResponse
from security import hash_password

router = APIRouter(prefix="/api/users", tags=["users"])


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, db: Annotated[Session, Depends(get_db)]) -> UserResponse:
    user = User(
        name=payload.name,
        company=payload.company,
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    try:
        db.flush()
        response = UserResponse.model_validate(user)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if (getattr(exc.orig, "sqlstate", None) == "23505"
                and exc.orig.diag.constraint_name == "users_email_key"):
            raise HTTPException(status_code=409, detail="Email already registered.") from exc
        raise
    return response
