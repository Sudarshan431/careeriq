"""Loads heavy models in a background thread at startup so the first user request isn't the one that pays
for it (observed: ~2 minutes for the first assistant call while sentence-transformers loaded).
Readiness stays "warming" (503 on /health/ready) until it finishes, whether it succeeded or fell back."""
from __future__ import annotations

import logging
import threading

from app.core.config import settings

logger = logging.getLogger(__name__)

_state = {"status": "disabled" if not settings.warm_models_on_startup else "pending"}


def status() -> str:
    return _state["status"]


def is_ready() -> bool:
    return _state["status"] in ("disabled", "ready", "fallback")


def _run() -> None:
    _state["status"] = "warming"
    try:
        from app.ml.embeddings.embedding_service import embed_texts, embedding_backend

        embed_texts(["warm up"])
        _state["status"] = "ready" if embedding_backend() == "sentence-transformer" else "fallback"
        logger.info("warmup_done status=%s", _state["status"])
    except Exception as exc:  # noqa: BLE001
        _state["status"] = "fallback"
        logger.warning("warmup_failed (%s); models will load lazily", type(exc).__name__)


def start_background() -> None:
    if not settings.warm_models_on_startup or _state["status"] != "pending":
        return
    threading.Thread(target=_run, name="model-warmup", daemon=True).start()
