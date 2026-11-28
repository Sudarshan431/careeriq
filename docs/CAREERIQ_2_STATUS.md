# CareerIQ 2.0: what exists, and how far it has been verified

Verification key: **Unit** = `unittest`/pytest unit tests. **Integration** = real FastAPI app against real PostgreSQL 16 and SQLite (added Nov 2026; earlier phases were verified only with unit tests). **Not run** = written but never executed against the real stack; run the commands below on your machine.

| Phase | Status | Verification |
|---|---|---|
| 1 RAG | Implemented: chunker, DB-backed retriever, retrieval-time access control, job ingestion, `POST /api/v1/rag/search`, `GET /api/v1/rag/health`, migration `0004` | Unit (chunking, ranking, access predicate, fallback). Migration, SQL scoping, endpoints: **not run** |
| 2 Real-data ML evaluation | **Not implemented** | – |
| 3 Hybrid recommender upgrade | **Not implemented** (existing content/semantic/hybrid unchanged) | – |
| 4 Agent | Implemented: 10 read-only tools, strict argument validation, bounded loop (5 rounds / 8 calls / 60 s, loop detection), Gemini tool calling, `POST /api/v1/agent/chat` | Unit (validation, injection attempts rejected, limits, provider parsing/retry). Live Gemini and endpoint: **not run** |
| 5 Memory | Implemented: history window + token budget + extractive summary; `DELETE /api/v1/agent/conversations/{id}` (owner-only) | Unit (budgeting). Endpoint and ownership against a DB: **not run** |
| 6 Background tasks | Table + migration only (`background_tasks`); no queue, endpoints or worker | – |
| 7 Security | Implemented: security headers, per-IP rate limit on login/register/chat (in-memory, per process), body-size limits (Content-Length based), startup secret check (reuses `DEBUG` switch), tool/result sanitization, no secrets in logs | Unit (limiter, helpers). Middleware wiring: **not run**. **Not done:** refresh-token rotation/revocation |
| 8 Observability | Implemented: `/health/live`, `/health/ready` (503 if DB down), `/metrics` (Prometheus text, aggregate labels only) | Unit (rendering). Endpoints: **not run** |
| 9 CI/CD | `.github/workflows/ci.yml` runs pytest and the frontend build; no deploy step | Workflow never executed |

## Known limitations
- Rate limiting is per process; multiple workers multiply the limit.
- Tool timeout is a soft check after the call returns (the DB session is not thread-safe, so a running handler cannot be killed).
- Content-Length based size limits don't cover chunked uploads.
- RAG uses TF-IDF fallback embeddings re-fit per query unless sentence-transformers is installed; fine for small corpora, not for large ones.
- No lockfile for the frontend; CI uses `npm install`.

## Verify on your machine (PowerShell)
```powershell
python -m pip install -r requirements-dev.txt
python -c "import app.main; print('app.main import OK')"
python -m pytest -q
alembic upgrade head
python -m uvicorn app.main:app --port 8000
curl http://localhost:8000/health/ready
curl http://localhost:8000/metrics
```
Then log in as a candidate and call `POST /api/v1/agent/chat` with `{"message": "What are my top skills?"}` (needs `GEMINI_API_KEY`).


## Nov 2026 update: verification actually run
- **216 tests pass** (157 unit + 59 integration) on PostgreSQL 16 and on SQLite.
- **Alembic 0001 to 0005** upgraded, downgraded to 0004 and upgraded again on PostgreSQL 16 with no enum errors. `alembic check` shows no drift on the new tables. Older tables have small nullability drift (columns the models mark NOT NULL are nullable in the migrations); not fixed.
- **Frontend:** `tsc` and `vite build` pass. A Playwright run in real Chromium covered: recruiter sign-up, create job with title, candidate sign-up and resume upload, ranked candidates showing the name, recruiter message, candidate reply, recruiter receiving the reply.
- **Bugs found and fixed while testing:** the job parser dropped the last skill of a list when another paragraph followed; form labels were not linked to inputs when no id was passed; 10 older integration tests were stale (written before auth existed).
- **Still not run:** live Gemini calls (agent and assistant), Docker image build, the GitHub Actions workflow, load tests.
- Phases 2, 3, 6 and refresh-token rotation are still not implemented.


## 2.1 production-hardening pass (2026-11-28)

**Verified in a development environment (2026-11-28):** 298 backend tests pass on a real PostgreSQL 16 (also SQLite); migrations 0001-0007 upgrade/downgrade/upgrade
on PostgreSQL and `alembic check` reports no drift (migration 0007 backfills NULLs - tested with a NULL-timestamp row); Playwright
end-to-end on the real stack (14/14): register, silent token refresh + rotation, profile edit, WebSocket chat delivery (~0.05 s),
password reset, email verification, lockout message, account deletion; backup -> restore round trip with the empty-target guard;
`pip-audit` and `npm audit` clean; Redis limiter logic tested with a fake client (shared counters, window reset, fail-open).
Load test (single uvicorn worker, local PostgreSQL, 20 concurrent users, 15 s): 170 req/s, 0 errors, p95 <= 175 ms on read endpoints.
These figures come from a single development machine and are not capacity claims.

**Fixed along the way:** 89 test resume files were tracked in git (now removed and ignored); schema drift between models and
older migrations; react-router advisory (upgraded to v7); a deployment without the `websockets` package silently degrades chat to polling.

**NOT verified / still open - be honest in any claim about production readiness:**
- Docker images were never built here (no Docker daemon) and the GitHub Actions workflow never ran; the new CI `docker` job is the first real test.
- Not deployed anywhere; no cloud infrastructure, TLS, DNS, secrets-manager, monitoring/alerting stack or log aggregation is provisioned (docs describe what to set up).
- Real Redis was not run (logic tested with a fake); real SMTP delivery not tested (sending is stubbed/logged without SMTP_HOST).
- Live Gemini was exercised manually (working with gemini-2.5-flash); it is not covered by automated tests.
- ML quality on real data remains unmeasured: `scripts/evaluate_ranking.py` exists but needs human-labelled data. The bundled models were trained on synthetic data.
- No independent penetration test, no formal privacy/legal review, no automated retention policy, no MFA/CAPTCHA.
- Background work still runs in-process (a simple DB-backed task table exists, no distributed queue/worker fleet); WebSocket fan-out is per process.
