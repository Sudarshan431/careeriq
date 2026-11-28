"""
Candidate <-> recruiter messaging.

Rules (enforced here, not in the client):
  * A RECRUITER may start a conversation only with a candidate who applied to one of their jobs.
  * A CANDIDATE may start a conversation only with the recruiter who posted a
    job the candidate has applied to (prevents unsolicited messages to recruiters).
  * Only the two participants can read or post in a thread; anyone else gets
    404 (indistinguishable from "doesn't exist").
  * ADMIN accounts do not take part in chat.
Candidate/recruiter identity always comes from the authenticated user,
never from the request body.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.models import CurrentUser, Role
from app.core.exceptions import ForbiddenError, NotFoundError
from app.db.models.application import Application
from app.db.models.candidate import Candidate
from app.db.models.chat import ChatMessage, ChatThread
from app.db.models.job import Job
from app.db.models.recruiter_profile import RecruiterProfile
from app.db.models.user import User
from app.services.names import display_name

MAX_MESSAGE_CHARS = 2000
MESSAGE_PAGE_LIMIT = 200


def clean_body(body: str) -> str:
    body = (body or "").strip()
    if not body:
        raise ValueError("Message must not be empty.")
    if len(body) > MAX_MESSAGE_CHARS:
        raise ValueError(f"Message is too long (max {MAX_MESSAGE_CHARS} characters).")
    return body


def _candidate_for(db: Session, user: CurrentUser) -> Candidate | None:
    return db.execute(select(Candidate).where(Candidate.user_id == user.id)).scalar_one_or_none()


def _require_participant(db: Session, user: CurrentUser, thread_id: uuid.UUID) -> ChatThread:
    thread = db.get(ChatThread, thread_id)
    if thread is None:
        raise NotFoundError("Conversation not found.")
    if user.role == Role.RECRUITER and thread.recruiter_user_id == user.id:
        return thread
    if user.role == Role.CANDIDATE:
        cand = _candidate_for(db, user)
        if cand is not None and thread.candidate_id == cand.id:
            return thread
    raise NotFoundError("Conversation not found.")


def _msg_dict(m: ChatMessage, viewer_id: uuid.UUID) -> dict:
    return {"id": str(m.id), "body": m.body, "sent_by_me": m.sender_user_id == viewer_id,
            "created_at": m.created_at.isoformat() if m.created_at else None, "read": m.read_at is not None}


def _thread_summary(db: Session, thread: ChatThread, user: CurrentUser) -> dict:
    if user.role == Role.RECRUITER:
        cand = db.get(Candidate, thread.candidate_id)
        other_name = display_name(cand.user if cand else None)
        other_detail = cand.headline if cand else None
    else:
        rec = db.get(User, thread.recruiter_user_id)
        profile = db.execute(select(RecruiterProfile).where(RecruiterProfile.user_id == thread.recruiter_user_id)).scalar_one_or_none()
        other_name = display_name(rec, fallback="Recruiter")
        other_detail = profile.company_name if profile else None
    last = db.execute(select(ChatMessage).where(ChatMessage.thread_id == thread.id).order_by(ChatMessage.created_at.desc()).limit(1)).scalar_one_or_none()
    unread = db.execute(select(func.count(ChatMessage.id)).where(
        ChatMessage.thread_id == thread.id, ChatMessage.sender_user_id != user.id, ChatMessage.read_at.is_(None))).scalar_one()
    job = db.get(Job, thread.job_id) if thread.job_id else None
    return {
        "id": str(thread.id), "other_party_name": other_name, "other_party_detail": other_detail,
        "job_title": job.title if job else None,
        "last_message": (last.body[:120] if last else None),
        "last_message_at": thread.last_message_at.isoformat() if thread.last_message_at else None,
        "unread_count": unread,
    }


def start_thread(db: Session, user: CurrentUser, message: str, candidate_id: uuid.UUID | None, job_id: uuid.UUID | None) -> dict:
    body = clean_body(message)
    if user.role == Role.RECRUITER:
        if candidate_id is None:
            raise ValueError("candidate_id is required.")
        if db.get(Candidate, candidate_id) is None:
            raise NotFoundError("Candidate not found.")
        from app.services.application_service import applied_candidate_ids_for_recruiter

        if candidate_id not in applied_candidate_ids_for_recruiter(db, user.id):
            raise ForbiddenError("You can only message candidates who applied to one of your jobs.")
        cand_id, recruiter_id = candidate_id, user.id
        if job_id is not None:
            job = db.get(Job, job_id)
            if job is None or job.recruiter_id != user.id:
                job_id = None  # only attach a job context the recruiter actually owns
    elif user.role == Role.CANDIDATE:
        cand = _candidate_for(db, user)
        if cand is None:
            raise NotFoundError("Candidate profile not found.")
        if job_id is None:
            raise ValueError("job_id is required.")
        job = db.get(Job, job_id)
        applied = db.execute(select(Application.id).where(Application.candidate_id == cand.id, Application.job_id == job_id)).first() if job else None
        if job is None or job.recruiter_id is None or applied is None:
            raise ForbiddenError("You can only message the recruiter of a job you have applied to.")
        cand_id, recruiter_id = cand.id, job.recruiter_id
    else:
        raise ForbiddenError("This account type cannot use chat.")

    thread = db.execute(select(ChatThread).where(ChatThread.candidate_id == cand_id, ChatThread.recruiter_user_id == recruiter_id)).scalar_one_or_none()
    if thread is None:
        thread = ChatThread(candidate_id=cand_id, recruiter_user_id=recruiter_id, job_id=job_id)
        db.add(thread)
        db.flush()
    _add_message(db, thread, user.id, body)
    db.commit()
    _nudge_other_party(db, thread, user.id)
    return _thread_summary(db, thread, user)


def _nudge_other_party(db: Session, thread: ChatThread, sender_id: uuid.UUID) -> None:
    """Best-effort real-time hint to the other participant's open sockets (never raises)."""
    try:
        from app.core.ws_hub import hub

        cand = db.get(Candidate, thread.candidate_id)
        for uid in {thread.recruiter_user_id, cand.user_id if cand else None} - {sender_id, None}:
            hub.notify(uid, {"type": "message", "thread_id": str(thread.id)})
    except Exception:  # noqa: BLE001
        pass


def _add_message(db: Session, thread: ChatThread, sender_id: uuid.UUID, body: str) -> ChatMessage:
    msg = ChatMessage(thread_id=thread.id, sender_user_id=sender_id, body=body)
    db.add(msg)
    thread.last_message_at = datetime.now(timezone.utc)
    return msg


def list_threads(db: Session, user: CurrentUser) -> list[dict]:
    if user.role == Role.RECRUITER:
        stmt = select(ChatThread).where(ChatThread.recruiter_user_id == user.id)
    elif user.role == Role.CANDIDATE:
        cand = _candidate_for(db, user)
        if cand is None:
            return []
        stmt = select(ChatThread).where(ChatThread.candidate_id == cand.id)
    else:
        raise ForbiddenError("This account type cannot use chat.")
    threads = db.execute(stmt.order_by(ChatThread.last_message_at.desc()).limit(100)).scalars().all()
    return [_thread_summary(db, t, user) for t in threads]


def get_messages(db: Session, user: CurrentUser, thread_id: uuid.UUID) -> dict:
    thread = _require_participant(db, user, thread_id)
    unread = db.execute(select(ChatMessage).where(ChatMessage.thread_id == thread.id, ChatMessage.sender_user_id != user.id, ChatMessage.read_at.is_(None))).scalars().all()
    now = datetime.now(timezone.utc)
    for m in unread:
        m.read_at = now
    if unread:
        db.commit()
    msgs = db.execute(select(ChatMessage).where(ChatMessage.thread_id == thread.id).order_by(ChatMessage.created_at.desc()).limit(MESSAGE_PAGE_LIMIT)).scalars().all()
    msgs.reverse()
    return {"thread": _thread_summary(db, thread, user), "messages": [_msg_dict(m, user.id) for m in msgs]}


def post_message(db: Session, user: CurrentUser, thread_id: uuid.UUID, body: str) -> dict:
    body = clean_body(body)
    thread = _require_participant(db, user, thread_id)
    msg = _add_message(db, thread, user.id, body)
    db.commit()
    db.refresh(msg)
    _nudge_other_party(db, thread, user.id)
    return _msg_dict(msg, user.id)
