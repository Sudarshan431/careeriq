"""
Controlled tool layer. The LLM can only *propose* a call to one of the tools
registered here; the backend validates the arguments against a strict schema,
executes the handler with identity taken from the authenticated ToolContext
(never from model-supplied arguments -- no tool schema declares a candidate_id,
so validation rejects one), and returns a sanitized result.

All tools are READ-ONLY. There is no tool that executes SQL, shell, Python,
HTTP requests or filesystem access, and none that writes/modifies data.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

from app.agent.sanitize import sanitize_tool_result
from app.agent.validation import ToolArgumentError, validate_arguments
from app.core.exceptions import CareerIQError, NotFoundError
from app.core.logging_config import get_logger

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = get_logger(__name__)

TOOL_TIMEOUT_SECONDS = 20.0
_UUID = {"type": "string", "format": "uuid"}


@dataclass(frozen=True)
class ToolContext:
    db: Session
    candidate_id: uuid.UUID  # from the authenticated JWT, set by the route


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict
    handler: Callable[[ToolContext, dict], object]


def _schema(props: dict | None = None, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props or {}, "required": required or []}


# ---- handlers (lazy imports keep app startup free of heavy deps) ----------

def _candidate_input(ctx: ToolContext) -> dict:
    from app.db.repositories.candidate_repository import CandidateRepository

    repo = CandidateRepository(ctx.db)
    candidate = repo.get_by_id(ctx.candidate_id)
    if candidate is None:
        raise NotFoundError("Candidate not found.")
    return repo.to_matching_input(candidate)


def _job_input(ctx: ToolContext, job_id: str) -> dict:
    from app.db.repositories.job_repository import JobRepository

    repo = JobRepository(ctx.db)
    job = repo.get_by_id(uuid.UUID(job_id))
    if job is None:
        raise NotFoundError("Job not found.")
    return repo.to_matching_input(job)


def _get_candidate_profile(ctx, args):
    c = _candidate_input(ctx)
    return {
        "skills": c["skills"],
        "experience_years": c["experience_years"],
        "education": [f"{e.get('degree') or ''} {e.get('field') or ''}".strip() for e in c["education"]],
    }


def _get_candidate_skills(ctx, args):
    return {"skills": _candidate_input(ctx)["skills"]}


def _analyze_skill_gap(ctx, args):
    from app.services.skill_gap_service import analyze_candidate_job_skill_gap

    return analyze_candidate_job_skill_gap(ctx.db, ctx.candidate_id, uuid.UUID(args["job_id"]))


def _search_jobs(ctx, args):
    from app.db.repositories.job_repository import JobRepository
    from app.rag.similarity import rank_texts_by_similarity

    repo = JobRepository(ctx.db)
    jobs = repo.list_all(limit=200)
    if not jobs:
        return {"jobs": []}
    inputs = [repo.to_matching_input(j) for j in jobs]
    texts = [f"{j['title']} {' '.join(j['required_skills'])} {' '.join(j['preferred_skills'])}" for j in inputs]
    ranked = rank_texts_by_similarity(args["query"], texts, top_k=args.get("limit", 5))
    return {"jobs": [{"job_id": inputs[i]["job_id"], "title": inputs[i]["title"], "location": inputs[i]["location"],
                      "required_skills": inputs[i]["required_skills"], "relevance": round(score, 3)} for i, score in ranked]}


def _get_job_details(ctx, args):
    j = _job_input(ctx, args["job_id"])
    return {k: j[k] for k in ("job_id", "title", "required_skills", "preferred_skills", "experience_required", "location", "employment_type")} | {"description": (j.get("description") or "")[:500]}


def _calculate_job_match(ctx, args):
    from app.ml.matching.baseline import baseline_match

    result = baseline_match(_candidate_input(ctx), _job_input(ctx, args["job_id"]))
    return {"match_score": result["match_score"], "breakdown": {k: v for k, v in result.items() if k != "match_score"}}


def _get_job_recommendations(ctx, args):
    from app.db.repositories.job_repository import JobRepository
    from app.services.recommendation_service import recommend_jobs

    repo = JobRepository(ctx.db)
    jobs = [repo.to_matching_input(j) for j in repo.list_all(limit=200)]
    if not jobs:
        return {"recommendations": []}
    return {"recommendations": recommend_jobs(_candidate_input(ctx), jobs, top_k=args.get("top_k", 5), strategy=args.get("strategy", "hybrid"))}


def _get_learning_recommendations(ctx, args):
    from app.services.learning_service import get_learning_recommendations_for_job

    return get_learning_recommendations_for_job(ctx.db, ctx.candidate_id, uuid.UUID(args["job_id"]))


def _get_career_plan(ctx, args):
    from app.services.career_plan_service import generate_plan_for_job

    return generate_plan_for_job(ctx.db, ctx.candidate_id, uuid.UUID(args["job_id"]), persist=False)  # read-only preview


def _get_applications(ctx, args):
    from app.services.application_service import list_my_applications

    return {"applications": list_my_applications(ctx.db, ctx.candidate_id)}


TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("get_candidate_profile", "Get the signed-in candidate's skills, experience years and education.", _schema(), _get_candidate_profile),
    Tool("get_candidate_skills", "Get the signed-in candidate's extracted skills.", _schema(), _get_candidate_skills),
    Tool("analyze_skill_gap", "Prioritized skill-gap analysis between the candidate and a job.", _schema({"job_id": _UUID}, ["job_id"]), _analyze_skill_gap),
    Tool("search_jobs", "Search available jobs by free-text query.", _schema({"query": {"type": "string", "maxLength": 200}, "limit": {"type": "integer", "minimum": 1, "maximum": 10}}, ["query"]), _search_jobs),
    Tool("get_job_details", "Get details of one job.", _schema({"job_id": _UUID}, ["job_id"]), _get_job_details),
    Tool("calculate_job_match", "Compute the candidate's match score for a job.", _schema({"job_id": _UUID}, ["job_id"]), _calculate_job_match),
    Tool("get_job_recommendations", "Recommend jobs for the candidate.", _schema({"top_k": {"type": "integer", "minimum": 1, "maximum": 10}, "strategy": {"type": "string", "enum": ["hybrid", "content", "semantic"]}}), _get_job_recommendations),
    Tool("get_learning_recommendations", "Learning recommendations for closing the gap to a job.", _schema({"job_id": _UUID}, ["job_id"]), _get_learning_recommendations),
    Tool("get_career_plan", "Preview a career plan toward a job (not saved).", _schema({"job_id": _UUID}, ["job_id"]), _get_career_plan),
    Tool("get_applications", "List the candidate's own job applications.", _schema(), _get_applications),
]}


def tool_specs() -> list[dict]:
    """OpenAI-compatible tool definitions sent to the model."""
    return [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}} for t in TOOLS.values()]


def execute_tool(ctx: ToolContext, name: str, arguments: dict, timeout_seconds: float = TOOL_TIMEOUT_SECONDS) -> dict:
    """Never raises. Returns {"ok": True, "result": ...} or {"ok": False, "error": ...}. Audit-logs name + outcome only (no arguments' content or results)."""
    tool = TOOLS.get(name)
    if tool is None:
        logger.warning("agent_tool name=%s outcome=unknown_tool", name[:60])
        return {"ok": False, "error": "Unknown tool."}
    start = time.perf_counter()
    try:
        args = validate_arguments(tool.parameters, arguments)
        result = tool.handler(ctx, args)
        elapsed = time.perf_counter() - start
        if elapsed > timeout_seconds:
            # Soft timeout: DB session is not thread-safe, so a running handler can't be killed safely; an over-budget result is discarded.
            logger.warning("agent_tool name=%s outcome=timeout elapsed=%.1fs", name, elapsed)
            return {"ok": False, "error": "Tool timed out."}
        logger.info("agent_tool name=%s outcome=ok elapsed_ms=%.0f", name, elapsed * 1000)
        return {"ok": True, "result": sanitize_tool_result(result)}
    except ToolArgumentError as e:
        logger.info("agent_tool name=%s outcome=invalid_arguments", name)
        return {"ok": False, "error": f"Invalid arguments: {e}"}
    except NotFoundError:
        return {"ok": False, "error": "Not found."}
    except CareerIQError as e:
        logger.warning("agent_tool name=%s outcome=app_error code=%s", name, getattr(e, "code", "?"))
        return {"ok": False, "error": "This capability is currently unavailable."}
    except Exception as e:  # noqa: BLE001 -- a tool failure must never crash the loop
        logger.error("agent_tool name=%s outcome=exception type=%s", name, type(e).__name__)
        return {"ok": False, "error": "Tool failed."}
