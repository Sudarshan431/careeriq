"""Candidate <-> recruiter chat: REST (source of truth) + a WebSocket that only nudges clients to refetch.
See app.services.chat_service for the rules."""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import require_authenticated
from app.auth.models import CurrentUser
from app.core.exceptions import CareerIQError
from app.db.session import get_db
from app.services import chat_service

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])


class ValidationFailure(CareerIQError):
    status_code = 422
    code = "VALIDATION_ERROR"


class StartThreadRequest(BaseModel):
    message: str = Field(min_length=1, max_length=chat_service.MAX_MESSAGE_CHARS)
    candidate_id: Optional[uuid.UUID] = None  # recruiters: who to message
    job_id: Optional[uuid.UUID] = None        # candidates: which applied-to job's recruiter to message


class PostMessageRequest(BaseModel):
    body: str = Field(min_length=1, max_length=chat_service.MAX_MESSAGE_CHARS)


def _run(fn, *args):
    try:
        return fn(*args)
    except ValueError as e:
        raise ValidationFailure(str(e))


@router.post("/threads", status_code=status.HTTP_201_CREATED, summary="Start (or continue) a conversation")
def start_thread(payload: StartThreadRequest, db: Session = Depends(get_db), user: CurrentUser = Depends(require_authenticated)):
    return _run(chat_service.start_thread, db, user, payload.message, payload.candidate_id, payload.job_id)


@router.get("/threads", summary="List my conversations")
def list_threads(db: Session = Depends(get_db), user: CurrentUser = Depends(require_authenticated)):
    return {"threads": chat_service.list_threads(db, user)}


@router.get("/threads/{thread_id}/messages", summary="Read a conversation (marks the other party's messages as read)")
def get_messages(thread_id: uuid.UUID, db: Session = Depends(get_db), user: CurrentUser = Depends(require_authenticated)):
    return chat_service.get_messages(db, user, thread_id)


@router.post("/threads/{thread_id}/messages", status_code=status.HTTP_201_CREATED, summary="Send a message")
def post_message(thread_id: uuid.UUID, payload: PostMessageRequest, db: Session = Depends(get_db), user: CurrentUser = Depends(require_authenticated)):
    return _run(chat_service.post_message, db, user, thread_id, payload.body)


AUTH_TIMEOUT_SECONDS = 10
WS_CLOSE_UNAUTHORIZED = 4401
WS_CLOSE_TOO_MANY = 4429


def _authenticate_ws_token(token: str):
    """Returns (user_id, exp_epoch) for a valid access token of an active user, else None."""
    from app.auth.security import decode_access_token
    from app.core.exceptions import CareerIQError
    from app.db.repositories.user_repository import UserRepository
    from app.db.session import SessionLocal

    try:
        claims = decode_access_token(token)
        uid = uuid.UUID(claims["sub"])
    except (CareerIQError, KeyError, ValueError):
        return None
    with SessionLocal() as db:
        user = UserRepository(db).get_by_id(uid)
        if user is None or not user.is_active:
            return None
    return uid, float(claims.get("exp", 0))


@router.websocket("/ws")
async def chat_socket(ws: WebSocket):
    """Real-time nudges. Protocol: connect, then send {"type":"auth","token":"<access token>"} within 10 s
    (the token is never put in the URL, so it can't leak into access logs). Server then sends
    {"type":"message","thread_id":...} when a new message arrives; the client re-reads via REST.
    The socket is closed (4401) when the access token expires so the client can refresh and reconnect."""
    from app.core.ws_hub import hub

    await ws.accept()
    hub.bind_loop(asyncio.get_running_loop())
    try:
        first = await asyncio.wait_for(ws.receive_json(), timeout=AUTH_TIMEOUT_SECONDS)
        token = first.get("token") if isinstance(first, dict) and first.get("type") == "auth" else None
        auth = await run_in_threadpool(_authenticate_ws_token, token) if isinstance(token, str) else None
    except (asyncio.TimeoutError, WebSocketDisconnect, ValueError, RuntimeError):
        auth = None
    if auth is None:
        await ws.close(code=WS_CLOSE_UNAUTHORIZED)
        return
    user_id, exp = auth
    if not hub.register(user_id, ws):
        await ws.close(code=WS_CLOSE_TOO_MANY)
        return
    try:
        await ws.send_json({"type": "ready"})
        while True:
            remaining = exp - time.time()
            if remaining <= 0:
                await ws.close(code=WS_CLOSE_UNAUTHORIZED)
                return
            try:
                msg = await asyncio.wait_for(ws.receive_text(), timeout=min(remaining, 60))
            except asyncio.TimeoutError:
                continue
            if len(msg) <= 64 and msg.strip().lower() == "ping":
                await ws.send_json({"type": "pong"})
            # anything else from the client is ignored: sending messages goes through the REST API
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        hub.unregister(user_id, ws)
