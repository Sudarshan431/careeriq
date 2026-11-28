from __future__ import annotations
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


class JobAnalyzeRequest(BaseModel):
    description: str


class JobRequirements(BaseModel):
    title: Optional[str] = None
    required_skills: List[str] = []
    preferred_skills: List[str] = []
    experience_required: Optional[int] = None
    education: List[str] = []
    location: Optional[str] = None
    employment_type: Optional[str] = None
    responsibilities: List[str] = []


class JobAnalyzeResponse(BaseModel):
    job: JobRequirements


class JobCreateRequest(BaseModel):
    """Recruiter job creation. `title` is explicit (and required) so it never depends on the parser guessing it."""
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=20, max_length=20000)
    company: Optional[str] = Field(default=None, max_length=200)
    location: Optional[str] = Field(default=None, max_length=200)
    employment_type: Optional[str] = Field(default=None, max_length=50)
    experience_required: Optional[int] = Field(default=None, ge=0, le=60)

    @field_validator("title", "description")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Must not be blank.")
        return v
