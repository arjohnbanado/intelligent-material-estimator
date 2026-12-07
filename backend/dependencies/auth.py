from typing import Annotated
from datetime import timedelta
from sqlalchemy import update

import jwt
from fastapi import Cookie, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from core.security import decode_access_token
from database import get_db
from models.user import User
from models.auth_session import AuthSession
from services.token_service import inactive, utcnow


def require_ui_request(x_requested_with: Annotated[str | None, Header()] = None):
    # Cross-origin scripts need CORS permission to send this header.
    if x_requested_with != "SpecPlan":
        raise HTTPException(403, "Invalid request.")


def current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    specplan_session: Annotated[str | None, Cookie()] = None,
):
    if specplan_session:
        try:
            user_id, family_id = decode_access_token(specplan_session)
        except (jwt.InvalidTokenError, ValueError):
            pass
        else:
            user = db.get(User, user_id)
            family = db.get(AuthSession, family_id)
            now = utcnow()
            if user and user.is_active and family and family.user_id == user_id and not family.revoked_at and not inactive(family, now):
                touch = (request.headers.get("X-SpecPlan-Activity") == "1"
                         and request.url.path != "/api/auth/session"
                         and family.last_activity_at <= now - timedelta(minutes=1))
                yield user
                if touch:
                    db.execute(update(AuthSession).where(
                        AuthSession.id == family_id, AuthSession.revoked_at.is_(None),
                        AuthSession.last_activity_at <= now - timedelta(minutes=1)
                    ).values(last_activity_at=now))
                    db.commit()
                return
    raise HTTPException(401, "Sign in to continue.", headers={"Cache-Control": "no-store"})


Database = Annotated[Session, Depends(get_db)]
ActiveUser = Annotated[User, Depends(current_user)]
