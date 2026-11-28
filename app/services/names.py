"""Display-name helpers shared by recruiter ranking and chat. Never exposes email addresses."""
from __future__ import annotations


def display_name(user, fallback: str = "Candidate (name not provided)") -> str:
    """Full name if set; otherwise a neutral label (accounts created before names were collected)."""
    name = (getattr(user, "full_name", None) or "").strip() if user is not None else ""
    return name or fallback
