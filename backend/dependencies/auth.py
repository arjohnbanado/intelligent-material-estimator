from typing import Annotated

import jwt
from fastapi import Cookie, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from core.security import decode_access_token
from database import get_db
from models.user import User


def require_ui_request(x_requested_with: Annotated[str | None, Header()] = None):
    # Cross-origin scripts need CORS permission to send this header.
    if x_requested_with != "SpecPlan":
        raise HTTPException(403, "Invalid request.")


def current_user(
    db: Annotated[Session, Depends(get_db)],
    specplan_session: Annotated[str | None, Cookie()] = None,
) -> User:
    if specplan_session:
        try:
            user_id = decode_access_token(specplan_session)
        except (jwt.InvalidTokenError, ValueError):
            pass
        else:
            user = db.get(User, user_id)
            if user and user.is_active:
                return user
    raise HTTPException(401, "Sign in to continue.", headers={"Cache-Control": "no-store"})


Database = Annotated[Session, Depends(get_db)]
ActiveUser = Annotated[User, Depends(current_user)]
