from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.auth import _PHONE_RE, _URL_RE, _clean

_NO_CLEAR = ("full_name", "company_name")  # required fields: may be changed but not blanked


class AccountUpdateRequest(BaseModel):
    """Partial update. Unknown fields are rejected; fields for the other role are rejected by the service."""
    model_config = ConfigDict(extra="forbid")

    full_name: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    # candidate
    headline: Optional[str] = None
    desired_role: Optional[str] = None
    summary: Optional[str] = None
    total_years_experience: Optional[float] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
    # recruiter
    company_name: Optional[str] = None
    designation: Optional[str] = None
    company_website: Optional[str] = None
    industry: Optional[str] = None
    company_size: Optional[str] = None

    @field_validator("full_name", "company_name")
    @classmethod
    def _required_text(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not (2 <= len(v) <= 200):
            raise ValueError("Must be between 2 and 200 characters.")
        return v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        v = _clean(v)
        if v is not None and not _PHONE_RE.match(v):
            raise ValueError("Phone number format is invalid.")
        return v if v is not None else ""  # "" means clear

    @field_validator("linkedin_url", "github_url", "company_website")
    @classmethod
    def _url(cls, v):
        if v is None:
            return v
        v = v.strip()
        if v and (len(v) > 300 or not _URL_RE.match(v)):
            raise ValueError("Must be a valid http(s) URL.")
        return v

    @field_validator("total_years_experience")
    @classmethod
    def _years(cls, v):
        if v is not None and not (0 <= v <= 60):
            raise ValueError("Years of experience must be between 0 and 60.")
        return v

    @field_validator("location", "headline", "desired_role", "designation", "industry", "company_size")
    @classmethod
    def _short(cls, v):
        if v is not None and len(v.strip()) > 200:
            raise ValueError("Value is too long (max 200 characters).")
        return v.strip() if v is not None else v

    @field_validator("summary")
    @classmethod
    def _summary(cls, v):
        if v is not None and len(v) > 4000:
            raise ValueError("Summary is too long (max 4000 characters).")
        return v.strip() if v is not None else v


class DeleteAccountRequest(BaseModel):
    password: str
    confirm: str  # must equal "DELETE"
