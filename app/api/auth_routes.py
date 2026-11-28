"""Authentication endpoints: register, login, /me."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_authenticated
from app.auth.models import CurrentUser
from app.db.session import get_db
from app.db.repositories.user_repository import UserRepository
from app.schemas.auth import (
    ChangePasswordRequest, ForgotPasswordRequest, LoginRequest, MessageResponse, RefreshRequest,
    RegisterRequest, ResetPasswordRequest, TokenResponse, UserResponse, VerifyEmailRequest,
)
from app.services import auth_service, token_service
from app.services.auth_service import authenticate_user, issue_token_for_user, register_user

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new CANDIDATE or RECRUITER account",
    description="Creates a new user. ADMIN accounts cannot be created through this endpoint. "
    "Passwords must be at least 8 characters and contain both letters and numbers.",
    responses={409: {"description": "An account with this email already exists"}},
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    candidate_profile = {k: getattr(payload, k) for k in ("location", "headline", "desired_role", "total_years_experience", "linkedin_url", "github_url")}
    recruiter_profile = {k: getattr(payload, k) for k in ("company_name", "designation", "company_website", "industry", "company_size")}
    recruiter_profile["location"] = payload.location
    user = register_user(
        db, payload.email, payload.password, payload.role,
        full_name=payload.full_name, phone=payload.phone,
        candidate_profile=candidate_profile, recruiter_profile=recruiter_profile,
    )
    return user


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Log in and receive a JWT access token",
    responses={401: {"description": "Invalid credentials or inactive account"}},
)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = authenticate_user(db, payload.email, payload.password)
    return issue_token_for_user(user, db)


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the currently authenticated user",
)
def me(current_user: CurrentUser = Depends(require_authenticated)):
    return current_user


@router.post("/refresh", response_model=TokenResponse, summary="Exchange a refresh token for a new access + refresh token (rotation)")
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    return auth_service.refresh_session(db, payload.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke this session's refresh token")
def logout(payload: RefreshRequest, db: Session = Depends(get_db)):
    token_service.revoke_refresh_token(db, payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke every session of the current user")
def logout_all(current_user: CurrentUser = Depends(require_authenticated), db: Session = Depends(get_db)):
    token_service.revoke_all_for_user(db, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/password/forgot", response_model=MessageResponse, status_code=status.HTTP_202_ACCEPTED, summary="Request a password-reset email")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    auth_service.request_password_reset(db, payload.email)
    return {"message": "If an account exists for that email, a reset link has been sent."}


@router.post("/password/reset", response_model=MessageResponse, summary="Set a new password using an emailed token")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    auth_service.reset_password(db, payload.token, payload.new_password)
    return {"message": "Password updated. Please sign in."}


@router.post("/password/change", response_model=MessageResponse, summary="Change password (requires current password)")
def change_password(payload: ChangePasswordRequest, current_user: CurrentUser = Depends(require_authenticated), db: Session = Depends(get_db)):
    auth_service.change_password(db, current_user.id, payload.current_password, payload.new_password)
    return {"message": "Password updated. Please sign in again."}


@router.post("/email/verify", response_model=MessageResponse, summary="Verify an email address using an emailed token")
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    auth_service.verify_email(db, payload.token)
    return {"message": "Email verified."}


@router.post("/email/resend", response_model=MessageResponse, status_code=status.HTTP_202_ACCEPTED, summary="Resend the verification email")
def resend_verification(current_user: CurrentUser = Depends(require_authenticated), db: Session = Depends(get_db)):
    user = UserRepository(db).get_by_id(current_user.id)
    if user is not None and not user.email_verified:
        auth_service.send_verification_email(db, user)
    return {"message": "If your email is not yet verified, a new link has been sent."}


@router.post("/email/resend-public", response_model=MessageResponse, status_code=status.HTTP_202_ACCEPTED, summary="Resend verification email for an unverified account (no sign-in needed; never reveals if the email exists)")
def resend_verification_public(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = UserRepository(db).get_by_email(payload.email)
    if user is not None and user.is_active and not user.email_verified:
        auth_service.send_verification_email(db, user)
    return {"message": "If that account exists and is not yet verified, a new link has been sent."}
