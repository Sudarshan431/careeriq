"""Agent chat: loads bounded history, runs the bounded tool loop, persists the turn. candidate_id always comes from the authenticated route."""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.agent.memory import build_history
from app.agent.orchestrator import run_agent
from app.agent.tools import ToolContext
from app.ai.llm_provider import get_llm_provider
from app.core.logging_config import Timer, get_logger
from app.db.repositories.assistant_repository import AssistantRepository

logger = get_logger(__name__)


def agent_chat(db: Session, candidate_id: uuid.UUID, message: str, conversation_id: uuid.UUID | None = None) -> dict:
    repo = AssistantRepository(db)
    with Timer(logger, "agent_chat"):
        conversation = repo.get_or_create_conversation(candidate_id, None, conversation_id)
        history = build_history([{"role": m.role, "content": m.content} for m in repo.list_messages(conversation.id)])
        repo.add_message(conversation, role="user", content=message)
        result = run_agent(get_llm_provider(), ToolContext(db=db, candidate_id=candidate_id), message, history)
        repo.add_message(conversation, role="assistant", content=result["answer"], context_snapshot={"tool_activity": result["tool_activity"]})
    logger.info("agent_chat: conversation_id=%s tools=%d stop=%s", conversation.id, len(result["tool_activity"]), result["stop_reason"])
    return {"answer": result["answer"], "conversation_id": str(conversation.id), "tool_activity": result["tool_activity"], "stop_reason": result["stop_reason"]}


def delete_conversation(db: Session, candidate_id: uuid.UUID, conversation_id: uuid.UUID) -> None:
    """Owner-only; a conversation that doesn't exist and one owned by someone else are indistinguishable (404)."""
    from app.core.exceptions import NotFoundError

    repo = AssistantRepository(db)
    conversation = repo.get_conversation(conversation_id)
    if conversation is None or conversation.candidate_id != candidate_id:
        raise NotFoundError("Conversation not found.")
    repo.delete_conversation(conversation)
