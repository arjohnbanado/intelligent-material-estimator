from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from models.user import User
from schemas.user import UserCreate, UserLogin


class EmailAlreadyExistsError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


DUMMY_PASSWORD_HASH = hash_password(
    "dummy-password-not-used-by-any-account"
)


def register_user(
    db: Session,
    data: UserCreate,
) -> User:
    email = str(data.email).strip().lower()

    existing_user = db.scalar(
        select(User).where(User.email == email)
    )

    if existing_user is not None:
        raise EmailAlreadyExistsError()

    user = User(
        name=data.name,
        company=data.company,
        email=email,
        password_hash=hash_password(data.password),
    )

    db.add(user)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()

        if (getattr(exc.orig, "sqlstate", None) == "23505"
                and exc.orig.diag.constraint_name == "users_email_key"):
            raise EmailAlreadyExistsError() from exc

        raise

    db.refresh(user)

    return user


def authenticate_user(
    db: Session,
    data: UserLogin,
) -> str:
    email = str(data.email).strip().lower()

    user = db.scalar(
        select(User).where(User.email == email)
    )

    if user is None:
        verify_password(
            data.password,
            DUMMY_PASSWORD_HASH,
        )

        raise InvalidCredentialsError()

    password_is_valid = verify_password(
        data.password,
        user.password_hash,
    )

    if not password_is_valid or not user.is_active:
        raise InvalidCredentialsError()

    user.last_login_at = datetime.now(timezone.utc)
    if user.password_hash.startswith("pbkdf2_sha256$"):
        user.password_hash = hash_password(data.password)

    db.commit()
    db.refresh(user)

    return create_access_token(user.id)
