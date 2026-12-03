from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from dependencies.auth import current_user, require_ui_request
from models.user import User
from schemas.auth import SessionUser
from schemas.user import UserLogin
from services.auth_service import InvalidCredentialsError, authenticate_user

router = APIRouter(prefix="/api/auth", tags=["authentication"])
cookie_options = dict(key="specplan_session", path="/api", httponly=True,
                      secure=settings.auth_cookie_secure, samesite="lax")


@router.post("/login", status_code=204, dependencies=[Depends(require_ui_request)])
def login(data: UserLogin, db: Annotated[Session, Depends(get_db)]) -> Response:
    try:
        token = authenticate_user(db, data)
    except InvalidCredentialsError as exc:
        raise HTTPException(401, "Incorrect email or password.") from exc
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.set_cookie(value=token, max_age=settings.jwt_access_token_expire_minutes * 60, **cookie_options)
    return response


@router.get("/session")
def session(response: Response, user: Annotated[User, Depends(current_user)]) -> SessionUser:
    response.headers["Cache-Control"] = "no-store"
    return SessionUser(name=user.name)


@router.post("/logout", status_code=204, dependencies=[Depends(require_ui_request)])
def logout() -> Response:
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie(**cookie_options)
    return response
