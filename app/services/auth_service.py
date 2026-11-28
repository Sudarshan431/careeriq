"""
Auth service: registration and login business logic. Routes call this, not
the repository directly, so validation/hashing/token-issuing logic lives in
one place.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app.auth.models import Role
from app.auth.security import create_access_token, hash_password, verify_password
from app.core.config import settings
from app.core.email import send_email
from app.core.exceptions import AccountLockedError, DuplicateUserError, EmailNotVerifiedError, InactiveUserError, InvalidCredentialsError, InvalidTokenError
from app.services import token_service
from app.db.repositories.candidate_repository import CandidateRepository
from app.db.repositories.user_repository import UserRepository

if TYPE_CHECKING:
    from app.db.models.user import User


def register_user(db: Session, email: str, password: str, role: Role, full_name: str | None = None, phone: str | None = None, candidate_profile: dict | None = None, recruiter_profile: dict | None = None) -> "User":

    repo = UserRepository(db)
    if repo.get_by_email(email) is not None:
        raise DuplicateUserError()

    # ADMIN cannot be self-assigned through public registration; only
    # CANDIDATE/RECRUITER are reachable here, per spec ("assign safe default role").
    safe_role = role if role in (Role.CANDIDATE, Role.RECRUITER) else Role.CANDIDATE

    user = repo.create(email=email, password_hash=hash_password(password), role=safe_role.value, full_name=full_name, phone=phone)

    # Every CANDIDATE gets an (initially empty) candidate profile row at
    # registration time so downstream resume/matching flows always have
    # somewhere to attach data.
    if safe_role == Role.CANDIDATE:
        CandidateRepository(db).create_for_user(user.id, **(candidate_profile or {}))
    elif safe_role == Role.RECRUITER and recruiter_profile:
        from app.db.models.recruiter_profile import RecruiterProfile

        db.add(RecruiterProfile(user_id=user.id, **recruiter_profile))
        db.commit()

    send_verification_email(db, user)
    return user


_DUMMY_HASH = hash_password("dummy-password-for-timing-equalisation-1")


def authenticate_user(db: Session, email: str, password: str) -> "User":
    """Verifies credentials with account lockout. Unknown emails and wrong passwords return the same error
    (and take similar time) so accounts cannot be enumerated."""
    repo = UserRepository(db)
    user = repo.get_by_email(email)
    if user is None:
        verify_password(password, _DUMMY_HASH)
        raise InvalidCredentialsError()

    now = datetime.now(timezone.utc)
    locked_until = token_service.aware(user.locked_until)
    if locked_until is not None and locked_until > now:
        raise AccountLockedError()

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
        if user.failed_login_attempts >= settings.max_failed_logins:
            user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
            user.failed_login_attempts = 0
        db.commit()
        raise InvalidCredentialsError()

    if not user.is_active:
        raise InactiveUserError()
    if settings.require_email_verification and not user.email_verified:
        raise EmailNotVerifiedError()

    if user.failed_login_attempts or user.locked_until:
        user.failed_login_attempts = 0
        user.locked_until = None
        db.commit()
    return user


def issue_token_for_user(user, db: Session | None = None) -> dict:
    role_value = user.role.value if hasattr(user.role, "value") else user.role
    token = create_access_token(subject=user.id, role=role_value)
    result = {"access_token": token, "token_type": "bearer", "expires_in_minutes": settings.jwt_access_token_expire_minutes, "refresh_token": None}
    if db is not None:
        result["refresh_token"] = token_service.issue_refresh_token(db, user.id)
    return result


def refresh_session(db: Session, raw_refresh_token: str) -> dict:
    user_id, new_refresh = token_service.rotate_refresh_token(db, raw_refresh_token)
    user = UserRepository(db).get_by_id(user_id)
    if user is None or not user.is_active:
        token_service.revoke_all_for_user(db, user_id)
        raise InvalidTokenError("Invalid refresh token.")
    out = issue_token_for_user(user)
    out["refresh_token"] = new_refresh
    return out


def send_verification_email(db: Session, user) -> None:
    raw = token_service.create_one_time_token(db, user.id, "email_verify", timedelta(hours=settings.email_verify_expire_hours))
    link = f"{settings.app_base_url.rstrip('/')}/verify-email?token={raw}"
    send_email(user.email, "Verify your CareerIQ email", f"Hi {user.full_name or ''},\n\nConfirm your email address:\n{link}\n\nThis link expires in {settings.email_verify_expire_hours} hours. If you did not sign up, ignore this email.")


def verify_email(db: Session, raw_token: str) -> None:
    user_id = token_service.consume_one_time_token(db, raw_token, "email_verify")
    user = UserRepository(db).get_by_id(user_id)
    if user is not None and user.email_verified_at is None:
        user.email_verified_at = datetime.now(timezone.utc)
        db.commit()


def request_password_reset(db: Session, email: str) -> None:
    """Always returns silently (no account enumeration); emails a link only if the account exists and is active."""
    user = UserRepository(db).get_by_email(email)
    if user is None or not user.is_active:
        return
    raw = token_service.create_one_time_token(db, user.id, "password_reset", timedelta(minutes=settings.password_reset_expire_minutes))
    link = f"{settings.app_base_url.rstrip('/')}/reset-password?token={raw}"
    send_email(user.email, "Reset your CareerIQ password", f"We received a request to reset your password:\n{link}\n\nThis link expires in {settings.password_reset_expire_minutes} minutes and can be used once. If you did not request it, ignore this email.")


def reset_password(db: Session, raw_token: str, new_password: str) -> None:
    user_id = token_service.consume_one_time_token(db, raw_token, "password_reset")
    user = UserRepository(db).get_by_id(user_id)
    if user is None:
        raise InvalidTokenError("Invalid token.")
    user.password_hash = hash_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()
    token_service.revoke_all_for_user(db, user.id)  # sign out every device


def change_password(db: Session, user_id, current_password: str, new_password: str) -> None:
    user = UserRepository(db).get_by_id(user_id)
    if user is None or not verify_password(current_password, user.password_hash):
        raise InvalidCredentialsError("Current password is incorrect.")
    user.password_hash = hash_password(new_password)
    db.commit()
    token_service.revoke_all_for_user(db, user.id)
