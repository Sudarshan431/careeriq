"""Refresh-token rotation (with reuse detection) and one-time tokens for password reset / email verification.
Raw tokens are random and shown once; only SHA-256 hashes are stored."""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import InvalidOneTimeTokenError, InvalidTokenError
from app.db.models.auth_token import OneTimeToken, RefreshToken

REUSE_GRACE_SECONDS = 10  # a just-rotated token presented again (double click, two tabs) is rejected without killing the session


def _now() -> datetime:
    return datetime.now(timezone.utc)


def aware(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; treat them as UTC."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ---------------- refresh tokens ----------------

def issue_refresh_token(db: Session, user_id: uuid.UUID, family_id: uuid.UUID | None = None) -> str:
    raw = secrets.token_urlsafe(48)
    db.add(RefreshToken(
        user_id=user_id, family_id=family_id or uuid.uuid4(), token_hash=_hash(raw),
        expires_at=_now() + timedelta(days=settings.jwt_refresh_token_expire_days),
    ))
    db.commit()
    return raw


def rotate_refresh_token(db: Session, raw: str) -> tuple[uuid.UUID, str]:
    """Validates + revokes the presented token and returns (user_id, new_raw_token)."""
    row = db.execute(select(RefreshToken).where(RefreshToken.token_hash == _hash(raw))).scalar_one_or_none()
    if row is None:
        raise InvalidTokenError("Invalid refresh token.")
    now = _now()
    if row.revoked_at is not None:
        # Reuse of an already-rotated token: likely theft. Kill the whole family unless it is an immediate retry.
        if (now - aware(row.revoked_at)).total_seconds() > REUSE_GRACE_SECONDS:
            revoke_family(db, row.family_id)
        raise InvalidTokenError("Invalid refresh token.")
    if aware(row.expires_at) <= now:
        raise InvalidTokenError("Refresh token has expired.")
    row.revoked_at = now
    db.commit()
    return row.user_id, issue_refresh_token(db, row.user_id, row.family_id)


def revoke_family(db: Session, family_id: uuid.UUID) -> None:
    db.execute(update(RefreshToken).where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None)).values(revoked_at=_now()))
    db.commit()


def revoke_refresh_token(db: Session, raw: str) -> None:
    """Logout: revokes the token's whole family. Unknown tokens are ignored (idempotent)."""
    row = db.execute(select(RefreshToken).where(RefreshToken.token_hash == _hash(raw))).scalar_one_or_none()
    if row is not None:
        revoke_family(db, row.family_id)


def revoke_all_for_user(db: Session, user_id: uuid.UUID) -> None:
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)).values(revoked_at=_now()))
    db.commit()


# ---------------- one-time tokens ----------------

def create_one_time_token(db: Session, user_id: uuid.UUID, purpose: str, ttl: timedelta) -> str:
    # Invalidate earlier unused tokens of the same purpose so only the newest link works.
    db.execute(update(OneTimeToken).where(OneTimeToken.user_id == user_id, OneTimeToken.purpose == purpose, OneTimeToken.used_at.is_(None)).values(used_at=_now()))
    raw = secrets.token_urlsafe(40)
    db.add(OneTimeToken(user_id=user_id, purpose=purpose, token_hash=_hash(raw), expires_at=_now() + ttl))
    db.commit()
    return raw


def consume_one_time_token(db: Session, raw: str, purpose: str) -> uuid.UUID:
    row = db.execute(select(OneTimeToken).where(OneTimeToken.token_hash == _hash(raw), OneTimeToken.purpose == purpose)).scalar_one_or_none()
    if row is None or row.used_at is not None or aware(row.expires_at) <= _now():
        raise InvalidOneTimeTokenError()
    row.used_at = _now()
    db.commit()
    return row.user_id
