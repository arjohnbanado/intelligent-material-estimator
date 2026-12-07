import base64
import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from config import settings


ALGORITHM = "HS256"

password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(
    password: str,
    password_hash: str,
) -> bool:
    if password_hash.startswith("pbkdf2_sha256$"):
        try:
            _, rounds, salt, digest = password_hash.split("$")
            if rounds != "600000":
                return False
            actual = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt, validate=True), int(rounds))
            return hmac.compare_digest(actual, base64.b64decode(digest, validate=True))
        except ValueError:
            return False
    return password_hasher.verify(
        password,
        password_hash,
    )


def create_access_token(user_id: UUID, family_id: UUID, token_id: UUID, issued_at: datetime) -> str:
    now = issued_at.replace(tzinfo=timezone.utc)

    expires_at = now + timedelta(
        minutes=settings.jwt_access_token_expire_minutes
    )

    payload = {
        "sub": str(user_id),
        "sid": str(family_id),
        "jti": str(token_id),
        "iat": now,
        "exp": expires_at,
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=ALGORITHM,
    )


def decode_access_token(token: str) -> tuple[UUID, UUID]:
    payload = jwt.decode(
        token,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=[ALGORITHM],
        options={
            "require": ["sub", "sid", "iat", "exp"],
        },
    )

    return UUID(payload["sub"]), UUID(payload["sid"])
