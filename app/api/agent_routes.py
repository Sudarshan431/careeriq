"""Agentic assistant endpoints (additive; /api/v1/assistant/chat is unchanged). candidate_id is resolved from the caller's JWT only -- never from the body."""
from __future__ import annotations

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import require_candidate
from app.auth.models import CurrentUser
from app.core.exceptions import NotFoundError
from app.db.repositories.candidate_repository import CandidateRepository
from app.db.session import get_db
from app.services.agent_service import agent_chat, delete_conversation

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])


class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: Optional[uuid.UUID] = None


class ToolActivity(BaseModel):
    tool: str
    status: str


class AgentChatResponse(BaseModel):
    answer: str
    conversation_id: str
    tool_activity: List[ToolActivity]
    stop_reason: str


def _candidate_id(db: Session, user: CurrentUser) -> uuid.UUID:
    candidate = CandidateRepository(db).get_by_user_id(user.id)
    if candidate is None:
        raise NotFoundError("Candidate profile not found.")
    return candidate.id


@router.post("/chat", response_model=AgentChatResponse, responses={503: {"description": "LLM unavailable"}})
def agent_chat_endpoint(payload: AgentChatRequest, db: Session = Depends(get_db), user: CurrentUser = Depends(require_candidate)):
    return agent_chat(db, _candidate_id(db, user), payload.message, payload.conversation_id)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation_endpoint(conversation_id: uuid.UUID, db: Session = Depends(get_db), user: CurrentUser = Depends(require_candidate)):
    delete_conversation(db, _candidate_id(db, user), conversation_id)
    return Response(status_code=204)
