"""Refresh rotation serialized per family. All persisted times are UTC."""
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from config import settings
from core.security import create_access_token
from models.auth_session import AuthSession, RefreshToken
from models.user import User


def utcnow():
    return datetime.now(UTC).replace(tzinfo=None)


class InvalidSession(Exception):
    pass


@dataclass
class Tokens:
    access: str
    refresh: str
    remaining_seconds: int


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def successor_secret(previous: str, successor_id: UUID) -> str:
    # Reconstruct exactly one successor during grace using the presented secret.
    message = f"specplan:refresh:v1:{successor_id}:{previous}".encode()
    return hmac.digest(settings.jwt_secret_key.get_secret_value().encode(), message, "sha256").hex()


def issue(db, family, raw, token_id, now):
    token = RefreshToken(id=token_id, family_id=family.id, digest=digest(raw), issued_at=now,
                         expires_at=now + timedelta(days=settings.refresh_token_days))
    db.add(token)
    return token


def finish(db, family, token, raw, now):
    pair = Tokens(create_access_token(family.user_id, family.id, token.id, token.issued_at), raw,
                  int((token.expires_at - now).total_seconds()))
    db.commit()
    return pair


def cleanup(db, now):
    cutoff = now - timedelta(days=30)
    db.execute(delete(RefreshToken).where(RefreshToken.expires_at < cutoff))
    db.execute(delete(AuthSession).where(
        (AuthSession.revoked_at < cutoff) |
        (AuthSession.last_activity_at < cutoff - timedelta(days=settings.session_inactivity_days))))


def start(db: Session, user: User) -> Tokens:
    now = utcnow()
    cleanup(db, now)
    family = AuthSession(id=uuid4(), user_id=user.id, created_at=now, last_activity_at=now)
    db.add(family)
    db.flush()
    raw = secrets.token_urlsafe(32)
    return finish(db, family, issue(db, family, raw, uuid4(), now), raw, now)


def lock_family(db, raw):
    family_id = select(RefreshToken.family_id).where(RefreshToken.digest == digest(raw)).scalar_subquery()
    return db.scalar(select(AuthSession).where(AuthSession.id == family_id).with_for_update())


def inactive(family, now):
    return family.last_activity_at <= now - timedelta(days=settings.session_inactivity_days)


def rotate(db: Session, raw: str) -> Tokens:
    family = lock_family(db, raw)
    now = utcnow()  # Start grace only after acquiring the family lock.
    if not family or family.revoked_at:
        raise InvalidSession()
    if inactive(family, now) or not db.get(User, family.user_id).is_active:
        family.revoked_at = now
        db.commit()
        raise InvalidSession()

    old = db.scalar(select(RefreshToken).where(RefreshToken.digest == digest(raw)))
    if old.consumed_at is not None:
        if now >= old.consumed_at + timedelta(seconds=settings.refresh_grace_seconds):
            family.revoked_at = now
            db.commit()
            raise InvalidSession()
        current = db.get(RefreshToken, old.successor_id)
        if old.expires_at <= now or not current or current.consumed_at or current.expires_at <= now:
            raise InvalidSession()
        return finish(db, family, current, successor_secret(raw, current.id), now)
    if old.expires_at <= now:
        raise InvalidSession()
    old.consumed_at = now
    old.successor_id = uuid4()
    replacement = successor_secret(raw, old.successor_id)
    current = issue(db, family, replacement, old.successor_id, now)
    return finish(db, family, current, replacement, now)


def revoke(db: Session, raw: str):
    family = lock_family(db, raw)
    if family and not family.revoked_at:
        family.revoked_at = utcnow()
        db.commit()


def revoke_access_family(db: Session, user_id: UUID, family_id: UUID):
    db.execute(update(AuthSession).where(
        AuthSession.id == family_id, AuthSession.user_id == user_id,
        AuthSession.revoked_at.is_(None)
    ).values(revoked_at=utcnow()))
    db.commit()
