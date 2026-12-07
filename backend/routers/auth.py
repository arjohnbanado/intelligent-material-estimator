from typing import Annotated

import jwt
from core.security import decode_access_token

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response

from config import settings
from dependencies.auth import ActiveUser, Database, require_ui_request
from schemas.auth import SessionUser
from schemas.user import UserLogin
from services import token_service
from services.auth_service import InvalidCredentialsError, authenticate_user

router = APIRouter(prefix="/api/auth", tags=["authentication"])
cookie_options = dict(httponly=True, secure=settings.auth_cookie_secure, samesite="lax")
RefreshCookie = Annotated[str | None, Cookie(alias="specplan_refresh")]


def token_response(tokens: token_service.Tokens):
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.set_cookie("specplan_session", tokens.access, path="/api",
                        max_age=settings.jwt_access_token_expire_minutes * 60, **cookie_options)
    response.set_cookie("specplan_refresh", tokens.refresh, path="/api/auth",
                        max_age=tokens.remaining_seconds, **cookie_options)
    return response


@router.post("/login", status_code=204, dependencies=[Depends(require_ui_request)])
def login(data: UserLogin, db: Database) -> Response:
    try:
        user = authenticate_user(db, data)
    except InvalidCredentialsError as exc:
        raise HTTPException(401, "Incorrect email or password.") from exc
    return token_response(token_service.start(db, user))


@router.post("/refresh", status_code=204, dependencies=[Depends(require_ui_request)])
def refresh(db: Database, raw: RefreshCookie = None) -> Response:
    try:
        return token_response(token_service.rotate(db, raw or ""))
    except token_service.InvalidSession as exc:
        raise HTTPException(401, "Sign in to continue.", headers={"Cache-Control": "no-store"}) from exc


@router.get("/session")
def session(response: Response, user: ActiveUser) -> SessionUser:
    response.headers["Cache-Control"] = "no-store"
    return SessionUser(name=user.name)


@router.post("/logout", status_code=204, dependencies=[Depends(require_ui_request)])
def logout(db: Database, raw: RefreshCookie = None,
           specplan_session: Annotated[str | None, Cookie()] = None) -> Response:
    if raw:
        token_service.revoke(db, raw)
    elif specplan_session:
        try:
            user_id, family_id = decode_access_token(specplan_session)
        except (jwt.InvalidTokenError, ValueError):
            pass
        else:
            token_service.revoke_access_family(db, user_id, family_id)
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie("specplan_session", path="/api", **cookie_options)
    response.delete_cookie("specplan_refresh", path="/api/auth", **cookie_options)
    return response
