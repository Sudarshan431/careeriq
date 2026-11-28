"""Recruiter-scoped endpoints: create jobs, rank candidates against a job."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import require_recruiter
from app.auth.models import CurrentUser, Role
from app.core.exceptions import NotFoundError
from app.core.logging_config import get_logger
from app.db.models.recruiter_profile import RecruiterProfile
from app.db.session import get_db
from app.db.repositories.application_repository import ApplicationRepository
from app.db.repositories.candidate_repository import CandidateRepository
from app.db.repositories.job_repository import JobRepository
from app.rag.ingestion import index_job_description
from app.schemas.job import JobCreateRequest
from app.schemas.matching import CandidateInput
from app.services.application_service import applied_candidate_ids_for_recruiter, rank_job_applicants
from app.services.job_service import analyze_job
from app.services.names import display_name
from app.services.matching_service import rank_candidates_for_job

router = APIRouter(prefix="/api/v1/recruiter", tags=["recruiter"])


def _is_uuid_in(value: str, allowed: set) -> bool:
    try:
        return uuid.UUID(str(value)) in allowed
    except ValueError:
        return False
logger = get_logger(__name__)


@router.get(
    "/candidates",
    summary="List candidates who applied to my jobs",
    description="Read-only listing of candidates who applied to at least one job owned by the caller "
    "(ADMIN sees all). Recruiters cannot browse candidates who have not applied to them.",
)
def list_candidates(limit: int = 100, db: Session = Depends(get_db), current_user: CurrentUser = Depends(require_recruiter)):
    repo = CandidateRepository(db)
    if current_user.role == Role.ADMIN:
        candidates = repo.list_all(limit=limit)
    else:
        allowed = applied_candidate_ids_for_recruiter(db, current_user.id)
        candidates = [c for c in (repo.get_by_id(cid) for cid in list(allowed)[:limit]) if c is not None]
    result = []
    for c in candidates:
        item = repo.to_matching_input(c)
        item["name"] = display_name(c.user)
        item["headline"] = c.headline
        result.append(item)
    return {"candidates": result}


@router.post(
    "/jobs",
    status_code=status.HTTP_201_CREATED,
    summary="Create and persist a job posting from a raw description",
    description="Parses the description with the existing job_parser and persists the job + its skills. RECRUITER/ADMIN only.",
)
def create_job(payload: JobCreateRequest, db: Session = Depends(get_db), current_user: CurrentUser = Depends(require_recruiter)):
    parsed = analyze_job(payload.description)
    # Recruiter-supplied values always win over what the parser guessed.
    parsed["title"] = payload.title
    for key in ("location", "employment_type", "experience_required"):
        value = getattr(payload, key)
        if value is not None:
            parsed[key] = value
    company = payload.company
    if not company:
        profile = db.execute(select(RecruiterProfile).where(RecruiterProfile.user_id == current_user.id)).scalar_one_or_none()
        company = profile.company_name if profile else None
    job = JobRepository(db).create_from_parsed_job(current_user.id, payload.description, parsed, company=company)
    try:
        index_job_description(db, job)
    except Exception as e:
        # RAG indexing is additive -- a failure here (e.g. embedding backend
        # unavailable) must never prevent the job itself from being created.
        # The existing non-RAG assistant/matching/recommendation flows don't
        # depend on this at all.
        logger.warning("rag_ingest_failed job_id=%s error=%s: %s", job.id, type(e).__name__, e)
    return {"job_id": str(job.id), "title": job.title, "company": job.company, "parsed": parsed}


@router.post(
    "/jobs/{job_id}/rank-candidates",
    summary="Rank a list of candidates against a persisted job",
    description="Deterministic ranking using the existing hybrid matcher. RECRUITER/ADMIN only.",
)
def rank_candidates_for_persisted_job(
    job_id: uuid.UUID,
    candidates: list[CandidateInput],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_recruiter),
):
    job = JobRepository(db).get_by_id(job_id)
    if job is None or (current_user.role != Role.ADMIN and job.recruiter_id != current_user.id):
        raise NotFoundError("Job not found.")
    if current_user.role != Role.ADMIN:
        # Only candidates who applied to THIS job may be ranked, whatever the client sends.
        applicants = {a.candidate_id for a in ApplicationRepository(db).list_by_job(job_id)}
        candidates = [c for c in candidates if c.candidate_id and _is_uuid_in(c.candidate_id, applicants)]
    job_input = JobRepository(db).to_matching_input(job)
    ranked = rank_candidates_for_job(job_input, [c.model_dump() for c in candidates])
    # Names are resolved server-side from the DB (never trusted from the client body).
    candidate_repo = CandidateRepository(db)
    for entry in ranked:
        entry["candidate_name"] = None
        try:
            candidate = candidate_repo.get_by_id(uuid.UUID(str(entry["candidate_id"])))
        except ValueError:
            candidate = None
        if candidate is not None:
            entry["candidate_name"] = display_name(candidate.user)
    return {"ranked_candidates": ranked}


@router.get(
    "/jobs/{job_id}/ranked-applicants",
    summary="Rank the candidates who applied to one of my jobs",
    description="Server-side: loads only this job's applicants and ranks them with the hybrid matcher. "
    "404 if the job is not yours.",
)
def ranked_applicants(job_id: uuid.UUID, db: Session = Depends(get_db), current_user: CurrentUser = Depends(require_recruiter)):
    return {"ranked_candidates": rank_job_applicants(db, job_id, current_user)}
