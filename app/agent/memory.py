"""
Conversation memory budgeting (pure, deterministic, no LLM, no DB).
Keeps the most recent turns within a message-count and approximate-token
budget; older turns are collapsed into one short extractive summary line
(user questions only -- assistant text is never re-fed as "facts").
"""
from __future__ import annotations

MAX_HISTORY_MESSAGES = 12
MAX_HISTORY_TOKENS = 1500  # approximate: ~4 chars/token
SUMMARY_MAX_CHARS = 400


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def build_history(messages: list[dict], max_messages: int = MAX_HISTORY_MESSAGES, max_tokens: int = MAX_HISTORY_TOKENS) -> list[dict]:
    msgs = [m for m in messages if m.get("role") in ("user", "assistant")]
    kept: list[dict] = []
    budget = max_tokens
    for m in reversed(msgs):
        cost = estimate_tokens(m["content"])
        if len(kept) >= max_messages or cost > budget:
            break
        kept.append(m)
        budget -= cost
    kept.reverse()
    dropped = msgs[: len(msgs) - len(kept)]
    if not dropped:
        return kept
    topics = [m["content"].strip().replace("\n", " ")[:80] for m in dropped if m["role"] == "user"]
    summary = "Earlier in this conversation the user asked about: " + "; ".join(topics) if topics else "Earlier turns omitted."
    return [{"role": "user", "content": summary[:SUMMARY_MAX_CHARS]}] + kept
