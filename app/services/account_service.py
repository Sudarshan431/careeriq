"""Account profile editing, personal-data export and account deletion (privacy / data-retention)."""
from __future__ import annotations

import logging

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.security import verify_password
from app.core.exceptions import ForbiddenError, InvalidCredentialsError, InvalidRequestError, NotFoundError
from app.db.file_storage import resume_storage
from app.db.models.application import Application
from app.db.models.assistant import AssistantConversation, AssistantMessage
from app.db.models.auth_token import OneTimeToken, RefreshToken
from app.db.models.chat import ChatMessage, ChatThread
from app.db.models.job import Job, JobSkill
from app.db.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.db.models.learning_plan import LearningPlan, LearningPlanItem
from app.db.models.matching import MatchingResult, SkillGapRecord
from app.db.models.recommendation import Recommendation
from app.db.models.recruiter_profile import RecruiterProfile
from app.db.models.user import User

logger = logging.getLogger(__name__)

USER_FIELDS = {"full_name", "phone"}
CANDIDATE_FIELDS = {"location", "headline", "desired_role", "summary", "total_years_experience", "linkedin_url", "github_url"}
RECRUITER_FIELDS = {"company_name", "designation", "company_website", "industry", "company_size", "location"}
_NULLABLE_BLANK = {"phone", "location", "headline", "desired_role", "summary", "linkedin_url", "github_url", "designation", "company_website", "industry", "company_size"}


def _role(user: User) -> str:
    return user.role.value if hasattr(user.role, "value") else user.role


def get_account_profile(db: Session, user: User) -> dict:
    out = {"id": str(user.id), "email": user.email, "role": _role(user), "full_name": user.full_name, "phone": user.phone, "email_verified": user.email_verified}
    if _role(user) == "CANDIDATE" and user.candidate:
        c = user.candidate
        out.update({k: getattr(c, k) for k in sorted(CANDIDATE_FIELDS)})
    elif _role(user) == "RECRUITER" and user.recruiter_profile:
        r = user.recruiter_profile
        out.update({k: getattr(r, k) for k in sorted(RECRUITER_FIELDS)})
    return out


def update_account_profile(db: Session, user: User, changes: dict) -> dict:
    role = _role(user)
    allowed = USER_FIELDS | (CANDIDATE_FIELDS if role == "CANDIDATE" else RECRUITER_FIELDS if role == "RECRUITER" else set())
    bad = sorted(set(changes) - allowed)
    if bad:
        raise InvalidRequestError(f"These fields are not available for your account type: {', '.join(bad)}.")
    for key, value in changes.items():
        if value == "" and key not in _NULLABLE_BLANK:
            raise InvalidRequestError(f"{key} cannot be empty.")
        value = None if value == "" else value
        if key in USER_FIELDS:
            setattr(user, key, value)
        elif role == "CANDIDATE" and user.candidate is not None:
            setattr(user.candidate, key, value)
        elif role == "RECRUITER" and user.recruiter_profile is not None:
            setattr(user.recruiter_profile, key, value)
        else:
            raise NotFoundError("Profile not found.")
    db.commit()
    db.refresh(user)
    return get_account_profile(db, user)


def _iso(v):
    return v.isoformat() if v is not None else None


def export_user_data(db: Session, user: User) -> dict:
    """Everything we hold about the user, as JSON. No password hash, no tokens, no other users' private data
    (counterpart names in chats are shown; counterpart emails are not)."""
    data = {"account": get_account_profile(db, user), "created_at": _iso(user.created_at)}
    threads = db.execute(select(ChatThread).where((ChatThread.recruiter_user_id == user.id) | (ChatThread.candidate_id == (user.candidate.id if user.candidate else None)))).scalars().all()
    data["chat_messages"] = [
        {"thread_id": str(m.thread_id), "sent_by_me": m.sender_user_id == user.id, "body": m.body, "sent_at": _iso(m.created_at)}
        for t in threads for m in t.messages
    ]
    if user.candidate:
        c = user.candidate
        data["profile"] = {
            "skills": [s.skill_name for s in c.skills],
            "education": [{"degree": e.degree, "field": e.field, "institution": e.institution, "graduation_year": e.graduation_year} for e in c.education],
            "experience": [{"role": e.role, "company": e.company, "duration_text": e.duration_text} for e in c.experience],
            "projects": [{"title": p.title, "description": p.description} for p in c.projects],
            "certifications": [{"name": x.name, "year": x.year} for x in c.certifications],
            "preferences": c.preferences,
        }
        data["resumes"] = [{"filename": r.filename, "type": r.file_type, "size_bytes": r.file_size, "uploaded_at": _iso(r.uploaded_at)} for r in c.resumes]
        apps = db.execute(select(Application, Job.title).join(Job, Job.id == Application.job_id).where(Application.candidate_id == c.id)).all()
        data["applications"] = [{"job_title": title, "status": a.status, "match_score": a.match_score, "applied_at": _iso(a.applied_at)} for a, title in apps]
        convs = db.execute(select(AssistantConversation).where(AssistantConversation.candidate_id == c.id)).scalars().all()
        data["assistant_conversations"] = [
            {"id": str(cv.id), "messages": [{"role": m.role, "content": m.content, "at": _iso(m.created_at)} for m in db.execute(select(AssistantMessage).where(AssistantMessage.conversation_id == cv.id).order_by(AssistantMessage.created_at)).scalars()]}
            for cv in convs
        ]
    if _role(user) == "RECRUITER":
        jobs = db.execute(select(Job).where(Job.recruiter_id == user.id)).scalars().all()
        data["jobs_posted"] = [{"id": str(j.id), "title": j.title, "company": j.company, "location": j.location, "created_at": _iso(j.created_at)} for j in jobs]
    return data


def _ids(db, stmt):
    return [r for r in db.execute(stmt).scalars().all()]


def _delete_job_dependents(db: Session, job_ids: list) -> None:
    if not job_ids:
        return
    mr_ids = _ids(db, select(MatchingResult.id).where(MatchingResult.job_id.in_(job_ids)))
    if mr_ids:
        db.execute(delete(SkillGapRecord).where(SkillGapRecord.matching_result_id.in_(mr_ids)))
    db.execute(delete(MatchingResult).where(MatchingResult.job_id.in_(job_ids)))
    db.execute(delete(Recommendation).where(Recommendation.job_id.in_(job_ids)))
    db.execute(delete(Application).where(Application.job_id.in_(job_ids)))
    db.execute(delete(JobSkill).where(JobSkill.job_id.in_(job_ids)))
    doc_ids = _ids(db, select(KnowledgeDocument.id).where(KnowledgeDocument.job_id.in_(job_ids)))
    if doc_ids:
        db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id.in_(doc_ids)))
        db.execute(delete(KnowledgeDocument).where(KnowledgeDocument.id.in_(doc_ids)))
    # Other people's rows that merely point at the job keep existing, with the link cleared.
    for model in (LearningPlan, AssistantConversation, ChatThread):
        db.query(model).filter(model.job_id.in_(job_ids)).update({"job_id": None}, synchronize_session=False)


def _delete_threads(db: Session, thread_ids: list) -> None:
    if thread_ids:
        db.execute(delete(ChatMessage).where(ChatMessage.thread_id.in_(thread_ids)))
        db.execute(delete(ChatThread).where(ChatThread.id.in_(thread_ids)))


def delete_account(db: Session, user: User, password: str, confirm: str) -> None:
    if _role(user) == "ADMIN":
        raise ForbiddenError("Administrator accounts cannot be deleted here.")
    if confirm != "DELETE":
        raise InvalidRequestError('Type DELETE to confirm account deletion.')
    if not verify_password(password, user.password_hash):
        raise InvalidCredentialsError("Password is incorrect.")

    user_id = user.id
    storage_keys: list[str] = []
    cand = user.candidate
    if cand is not None:
        cid = cand.id
        storage_keys = [r.storage_key for r in cand.resumes]
        conv_ids = _ids(db, select(AssistantConversation.id).where(AssistantConversation.candidate_id == cid))
        if conv_ids:
            db.execute(delete(AssistantMessage).where(AssistantMessage.conversation_id.in_(conv_ids)))
        db.execute(delete(AssistantConversation).where(AssistantConversation.candidate_id == cid))
        _delete_threads(db, _ids(db, select(ChatThread.id).where(ChatThread.candidate_id == cid)))
        plan_ids = _ids(db, select(LearningPlan.id).where(LearningPlan.candidate_id == cid))
        if plan_ids:
            db.execute(delete(LearningPlanItem).where(LearningPlanItem.plan_id.in_(plan_ids)))
        db.execute(delete(LearningPlan).where(LearningPlan.candidate_id == cid))
        mr_ids = _ids(db, select(MatchingResult.id).where(MatchingResult.candidate_id == cid))
        if mr_ids:
            db.execute(delete(SkillGapRecord).where(SkillGapRecord.matching_result_id.in_(mr_ids)))
        db.execute(delete(MatchingResult).where(MatchingResult.candidate_id == cid))
        db.execute(delete(Recommendation).where(Recommendation.candidate_id == cid))
        db.execute(delete(Application).where(Application.candidate_id == cid))
        doc_ids = _ids(db, select(KnowledgeDocument.id).where(KnowledgeDocument.candidate_id == cid))
        if doc_ids:
            db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id.in_(doc_ids)))
            db.execute(delete(KnowledgeDocument).where(KnowledgeDocument.id.in_(doc_ids)))
    if _role(user) == "RECRUITER":
        _delete_threads(db, _ids(db, select(ChatThread.id).where(ChatThread.recruiter_user_id == user_id)))
        _delete_job_dependents(db, _ids(db, select(Job.id).where(Job.recruiter_id == user_id)))
        db.execute(delete(Job).where(Job.recruiter_id == user_id))
        db.execute(delete(RecruiterProfile).where(RecruiterProfile.user_id == user_id))
    db.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id))
    db.execute(delete(OneTimeToken).where(OneTimeToken.user_id == user_id))
    db.commit()
    db.expire_all()
    user = db.get(User, user_id)
    db.delete(user)  # ORM cascades the candidate profile and its child rows
    db.commit()

    for key in storage_keys:  # files last: a DB failure above must not leave a profile without its files
        try:
            resume_storage.delete(key)
        except Exception as exc:  # noqa: BLE001
            logger.warning("resume_file_delete_failed (%s)", type(exc).__name__)
    logger.info("account_deleted user_id=%s role=%s", user_id, _role(user))
