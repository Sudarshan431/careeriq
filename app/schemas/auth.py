from __future__ import annotations

import re
import uuid

from typing import Optional

from pydantic import BaseModel, EmailStr, field_validator, model_validator

from app.auth.models import Role

_PASSWORD_MIN_LENGTH = 8
_PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-()]{6,19}$")
_URL_RE = re.compile(r"^https?://[^\s]+$", re.IGNORECASE)


def _clean(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    v = v.strip()
    return v or None


def check_password_strength(v: str) -> str:
    if len(v) < _PASSWORD_MIN_LENGTH:
        raise ValueError(f"Password must be at least {_PASSWORD_MIN_LENGTH} characters.")
    if len(v) > 128:
        raise ValueError("Password must be at most 128 characters.")
    if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
        raise ValueError("Password must contain both letters and numbers.")
    return v


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    role: Role = Role.CANDIDATE  # RECRUITER may self-register; ADMIN must be provisioned separately (see auth_service)
    full_name: str
    phone: Optional[str] = None

    # Candidate-only (ignored for recruiters)
    location: Optional[str] = None
    headline: Optional[str] = None
    desired_role: Optional[str] = None
    total_years_experience: Optional[float] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None

    # Recruiter-only (company_name is required for recruiters)
    company_name: Optional[str] = None
    designation: Optional[str] = None
    company_website: Optional[str] = None
    industry: Optional[str] = None
    company_size: Optional[str] = None

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        return check_password_strength(v)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        v = v.strip()
        if not (2 <= len(v) <= 120):
            raise ValueError("Full name must be between 2 and 120 characters.")
        return v

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        v = _clean(v)
        if v is not None and not _PHONE_RE.match(v):
            raise ValueError("Phone number format is invalid.")
        return v

    @field_validator("linkedin_url", "github_url", "company_website")
    @classmethod
    def validate_url(cls, v: Optional[str]) -> Optional[str]:
        v = _clean(v)
        if v is not None and (len(v) > 300 or not _URL_RE.match(v)):
            raise ValueError("Must be a valid http(s) URL.")
        return v

    @field_validator("total_years_experience")
    @classmethod
    def validate_years(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and not (0 <= v <= 60):
            raise ValueError("Years of experience must be between 0 and 60.")
        return v

    @field_validator("location", "headline", "desired_role", "company_name", "designation", "industry", "company_size")
    @classmethod
    def trim_text(cls, v: Optional[str]) -> Optional[str]:
        v = _clean(v)
        if v is not None and len(v) > 200:
            raise ValueError("Value is too long (max 200 characters).")
        return v

    @model_validator(mode="after")
    def recruiter_needs_company(self):
        if self.role == Role.RECRUITER and not self.company_name:
            raise ValueError("Company name is required for recruiter accounts.")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    refresh_token: Optional[str] = None


class RefreshRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _strong(cls, v: str) -> str:
        return check_password_strength(v)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _strong(cls, v: str) -> str:
        return check_password_strength(v)


class VerifyEmailRequest(BaseModel):
    token: str


class MessageResponse(BaseModel):
    message: str


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    role: Role
    is_active: bool
    full_name: Optional[str] = None
    email_verified: bool = False

    class Config:
        from_attributes = True
