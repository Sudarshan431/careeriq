# CareerIQ

CareerIQ is an AI-powered career intelligence platform. Candidates upload resumes, get skills extracted, see how they
match jobs, understand their skill gaps, receive learning plans, and chat with an AI career assistant. Recruiters post
jobs, review and rank the candidates who applied, and message them.

**Stack:** FastAPI · SQLAlchemy 2 / Alembic · PostgreSQL · JWT with role-based access control · scikit-learn and
Sentence-Transformers · Google Gemini (OpenAI-compatible endpoint) · React 18 / TypeScript / Vite / Tailwind CSS.

## Features

- **Resume and job parsing** (PDF/DOCX/TXT): taxonomy-driven skill, education, experience and project extraction.
- **Matching and ranking:** transparent rule-based baseline plus a hybrid semantic score (Sentence-Transformers, with an
  automatic TF-IDF fallback), a candidate–job classifier, and job recommendations with explanations.
- **Career intelligence:** prioritised skill-gap analysis, dependency-ordered learning recommendations, persisted career plans.
- **AI Career Assistant** and a tool-using **agent**: Gemini-backed, grounded in the caller's own data; the model has
  read-only tools only and cannot reach the database, shell, filesystem or URLs. Retry/backoff, an optional fallback model
  and an overall time budget handle provider overload.
- **RAG** over job descriptions with retrieval-time authorization (TF-IDF fallback when embeddings are unavailable).
- **Recruiter workflow:** job posting with title, application tracking and status updates, ranked applicants, recruiters see only their own jobs and applicants.
- **Candidate ↔ recruiter chat** (REST + WebSocket notifications with polling fallback).
- **Accounts:** registration with profile details, rotating refresh tokens, email verification, password reset/change,
  account lockout, profile editing, personal-data export and account deletion.
- **Operations:** security headers, rate limiting (in-memory or Redis), request-size limits, structured error envelope,
  JSON logging option, `/health/live`, `/health/ready`, Prometheus-format `/metrics`.

## Architecture

```text
React (frontend/)
     |
FastAPI (app/main.py)  -- middleware: body limits, rate limiting, security headers, metrics
     |
Auth / RBAC (app/auth/)       JWT access tokens + rotating refresh tokens, role and ownership checks
     |
API routers (app/api/)        thin: validation and dependency wiring only
     |
Services (app/services/)      business rules and orchestration
     |
NLP / ML / AI (app/nlp, app/ml, app/ai, app/agent, app/rag)
     |
Repositories (app/db/repositories/)   the only place SQLAlchemy queries live
     |
SQLAlchemy models (app/db/models/) + Alembic migrations (alembic/)
     |
PostgreSQL
```

## Local setup

Prerequisites: Python 3.12, Node.js 20+, PostgreSQL 16 (or Docker).

### Backend (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m spacy download en_core_web_sm
Copy-Item .env.example .env          # then edit JWT_SECRET_KEY, DATABASE_URL, GEMINI_API_KEY
docker compose up -d postgres        # or point DATABASE_URL at your own PostgreSQL
alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```

### Backend (macOS / Linux)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m spacy download en_core_web_sm
cp .env.example .env                 # then edit JWT_SECRET_KEY, DATABASE_URL, GEMINI_API_KEY
docker compose up -d postgres
alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```

Interactive API docs: <http://127.0.0.1:8000/docs>. `.env` is only read at startup, so restart the server after editing it.

### Frontend

```bash
cd frontend
npm ci
npm run dev        # http://localhost:5173   (set VITE_API_BASE_URL if the API is not on http://localhost:8000)
npm run build      # type-check + production build
npm run lint
```

### ML training / demo scripts (no database required)

```bash
python scripts/generate_synthetic_data.py
python scripts/prepare_data.py
python scripts/train_matching.py
python scripts/evaluate_models.py
python scripts/train_recommendation.py
python scripts/demo.py
```

## Environment variables

Everything is configured through the environment; see `.env.example` (placeholders only) and
`.env.production.example`. Never commit a real `.env`.

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy URL | `postgresql+psycopg://careeriq:careeriq@localhost:5432/careeriq` |
| `JWT_SECRET_KEY` | Signs JWTs. With `DEBUG=false` the app refuses to start on a placeholder or short (<32 chars) value | placeholder |
| `JWT_ALGORITHM`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | Token settings | `HS256`, `30`, `14` |
| `DEBUG` | `true` only for local development (relaxes the secret check, logs dev emails) | `true` |
| `CORS_ORIGINS` | Allowed browser origins | `http://localhost:5173` |
| `GEMINI_API_KEY` | Google Gemini key. Empty = assistant/agent disabled, everything else works | empty |
| `GEMINI_BASE_URL` | OpenAI-compatible endpoint | `https://generativelanguage.googleapis.com/v1beta/openai` |
| `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL` | Primary model and an optional second model tried once if the primary stays unavailable | `gemini-2.5-flash`, `gemini-2.5-flash-lite` |
| `GEMINI_{CONNECT,READ,WRITE,POOL}_TIMEOUT_SECONDS` | Per-phase HTTP timeouts | `5`, `30`, `10`, `5` |
| `GEMINI_MAX_RETRIES`, `GEMINI_RETRY_BASE_DELAY_SECONDS` | Retries on 429/5xx/timeouts with exponential backoff | `2`, `1.0` |
| `GEMINI_TOTAL_TIMEOUT_SECONDS` | Overall budget across retries and the fallback model | `60` |
| `RATE_LIMIT_ENABLED`, `REDIS_URL` | Per-IP rate limiting; set `REDIS_URL` to share limits across workers/instances | `true`, empty |
| `MAX_FAILED_LOGINS`, `LOCKOUT_MINUTES` | Account lockout | `5`, `15` |
| `REQUIRE_EMAIL_VERIFICATION` | Block sign-in until the email is verified (enable once SMTP works) | `false` |
| `PASSWORD_RESET_EXPIRE_MINUTES`, `EMAIL_VERIFY_EXPIRE_HOURS` | Link lifetimes | `30`, `24` |
| `APP_BASE_URL` | Public site URL used in emails | `http://localhost:5173` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_USE_TLS` | Outgoing email. Empty host = nothing is sent (with `DEBUG=true` the link is logged) | empty / `587` / … / `true` |
| `LOG_FORMAT` | `text` or `json` | `text` |
| `WARM_MODELS_ON_STARTUP` | Load the embedding model in the background at startup | `true` |

## Authentication and authorization

Roles: `CANDIDATE`, `RECRUITER`, `ADMIN` (admin accounts are provisioned directly in the database, never through the API).

```bash
curl -X POST http://localhost:8000/api/v1/auth/register -H "Content-Type: application/json" \
  -d '{"email":"candidate@example.com","password":"StrongPass1","role":"CANDIDATE","full_name":"Asha Rao"}'
curl -X POST http://localhost:8000/api/v1/auth/login -H "Content-Type: application/json" \
  -d '{"email":"candidate@example.com","password":"StrongPass1"}'
# -> {"access_token": "...", "refresh_token": "...", "token_type": "bearer", "expires_in_minutes": 30}
curl http://localhost:8000/api/v1/auth/me -H "Authorization: Bearer <access_token>"
```

- Passwords: 8–128 characters with letters and numbers; recruiters must supply a company name.
- Refresh tokens rotate on every use; replaying an already-used token revokes the whole session. Only hashes are stored.
- After `MAX_FAILED_LOGINS` failures the account is locked for `LOCKOUT_MINUTES`.
- Password reset and change revoke all sessions. Access tokens cannot be revoked individually and expire on their own.
- Ownership is enforced server-side: another user's resources return `404`/`403` regardless of role.

Errors use one envelope: `{"error": {"code": "FORBIDDEN", "message": "...", "request_id": "..."}}`.

## API overview

Full, always-current reference: Swagger UI at `/docs` (OpenAPI at `/openapi.json`).

| Area | Endpoints | Access |
|---|---|---|
| Auth | `POST /api/v1/auth/{register,login,refresh,logout,logout-all}`, `GET /auth/me`, `POST /auth/password/{forgot,reset,change}`, `POST /auth/email/{verify,resend,resend-public}` | register/login/refresh/forgot/reset/verify public; others authenticated |
| Account | `GET,PATCH /api/v1/account/profile`, `GET /account/export`, `POST /account/delete` | any authenticated user |
| Candidates | `GET /candidates/me`, `GET /candidates/{id}`, `POST /candidates/{id}/resume`, `POST /candidates/{id}/workflow` | the candidate themself (or admin) |
| Jobs | `GET /jobs`, `GET /jobs/{id}` (recruiters see only their own), `POST /jobs/{id}/apply` | authenticated; apply = candidate |
| Applications | `GET /applications/me`, `GET /jobs/{id}/applications`, `PATCH /applications/{id}/status` | candidate (own) / job-owning recruiter |
| Recruiter | `POST /recruiter/jobs`, `GET /recruiter/candidates`, `POST /recruiter/jobs/{id}/rank-candidates`, `GET /recruiter/jobs/{id}/ranked-applicants` | recruiter (own jobs, applicants only) |
| Matching | `POST /matching/calculate`, `POST /matching/rank-candidates`, `POST /recommendations/jobs` | `rank-candidates`: recruiter; recommendations: candidate |
| Career intelligence | `GET /skill-gaps/candidates/{id}/jobs/{job_id}`, `GET,POST /learning/...`, `POST,GET /career-plans/...`, `POST /skills/gap` | candidate (own) / authenticated |
| Parsing | `POST /resume/analyze`, `POST /job/analyze` | candidate / authenticated |
| AI | `POST /assistant/chat`, `POST /agent/chat`, `DELETE /agent/conversations/{id}`, `POST /rag/search`, `GET /rag/health` | candidate (assistant, agent); authenticated (rag) |
| Chat | `GET,POST /chat/threads`, `GET,POST /chat/threads/{id}/messages`, WebSocket `/api/v1/chat/ws` | the two participants only |
| Operations | `GET /health`, `/health/live`, `/health/ready`, `/metrics`, `GET /api/v1/models` | public (restrict `/metrics` at the proxy) |

### Job application workflow

Candidate: browse jobs → apply → track applications. Recruiter: post a job → review applicants → update status.
Statuses are `APPLIED`, `REVIEWING`, `SHORTLISTED`, `REJECTED`, `INTERVIEW`, `HIRED` and are stored as plain strings (not
PostgreSQL enums). The match score is computed once, when the candidate applies, and stored on the application.
`(candidate_id, job_id)` is unique at the database level. A recruiter can read or update only applications for jobs they own.

### Chat rules

A recruiter can message only candidates who applied to one of their jobs; a candidate can message only the recruiter of a
job they applied to. One thread per pair; only the two participants can read it. The WebSocket carries only a
"new message" notification (token sent in the first frame, never in the URL); clients re-read through REST and fall back to
polling if the socket is unavailable. WebSocket notifications are per server process.

### AI assistant design

`app/ai/context_builder.py` assembles structured, already-authorized data (the model never queries data itself);
`app/ai/prompt_builder.py` embeds it as delimited JSON with rules to treat it as data, not instructions;
`app/ai/llm_provider.py` calls Gemini through its OpenAI-compatible endpoint with retry/backoff on 429/5xx/timeouts (never on
401/403 or other 4xx), a total time budget and an optional fallback model. Auth failures and rate limits surface as distinct
error codes; API keys are never logged. The assistant resolves the candidate from the caller's token and cannot be pointed
at another user's data.

If the assistant reports "currently unavailable": check logs for `provider=gemini … status=`. 503/timeouts mean the model
is overloaded (set `GEMINI_FALLBACK_MODEL`, or pick a different stable `GEMINI_MODEL`); a 400 logs Google's reason text;
401/403 means the key is invalid or restricted; 429 means quota.

## Database

Migrations live in `alembic/versions/` (`0001`–`0007`). `alembic upgrade head` creates everything; `alembic check` verifies the
models and migrations agree. Core tables:

```text
users -+- candidates -+- candidate_skills / education / experience / projects / certifications
       |              +- resumes, matching_results (-- skill_gaps), recommendations, applications
       |              +- learning_plans (-- learning_plan_items), assistant_conversations (-- assistant_messages)
       +- recruiter_profiles
       +- jobs -- job_skills
chat_threads -- chat_messages          knowledge_documents -- knowledge_chunks (RAG)
refresh_tokens, one_time_tokens        background_tasks, model_versions
```

Status and role columns are plain strings except `users.role`, which uses a PostgreSQL enum created in `0001`.

## Docker and deployment

- **Development:** `docker-compose.yml` starts PostgreSQL and the API (`docker compose up`).
- **Production-style stack:** `docker-compose.prod.yml` runs PostgreSQL, Redis, a one-shot `migrate` job, the API and an
  nginx container serving the built frontend and proxying `/api` (including the WebSocket). Copy
  `.env.production.example` to `.env.production`, fill it in, then:

  ```bash
  docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
  ```

  Only the web container is published. Run TLS termination in front of it.
- **Runbook, backups, secrets, monitoring, incidents:** [docs/PRODUCTION_RUNBOOK.md](docs/PRODUCTION_RUNBOOK.md).
  Privacy and retention: [docs/PRIVACY_AND_RETENTION.md](docs/PRIVACY_AND_RETENTION.md).
  Security notes: [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md).
  Project status: [docs/CAREERIQ_2_STATUS.md](docs/CAREERIQ_2_STATUS.md).
- **Ops scripts** (`scripts/ops/`): `backup_db.sh`, `restore_db.sh`, `purge_expired.py` (expired token cleanup).
  `scripts/load_test.py` is a small load generator; `scripts/evaluate_ranking.py` evaluates ranking against human-labelled data.

## Tests

```bash
pytest -v                                      # full suite
python -m unittest discover -s tests/unit -v   # unit tests only (no external services)
cd frontend && npm run build && npm run lint
```

Integration tests need a reachable `DATABASE_URL` and **create and drop tables in that database**, so point it at a
disposable database (they skip cleanly when none is reachable):

```bash
export DATABASE_URL=postgresql+psycopg://careeriq:careeriq@localhost:5432/careeriq_test
pytest
```

CI (`.github/workflows/ci.yml`) runs migrations and the backend suite against PostgreSQL, the frontend type-check, build and
lint, dependency audits and Docker image builds. It does not deploy.

## ML models

See [MODEL_CARD.md](MODEL_CARD.md). In short: skill extraction is taxonomy-driven phrase matching; baseline matching is a
transparent weighted rule combination; the candidate–job classifier is a Logistic Regression trained on **synthetic**
data (its metrics show the pipeline works, not real-world hiring accuracy); semantic similarity uses Sentence-Transformer
embeddings with an automatic TF-IDF cosine fallback (the active backend is reported in API responses); recommendations
combine TF-IDF/skill-overlap content scoring with an optional semantic blend. Scores are decision-support signals, never
hiring verdicts.

## Known limitations

- ML models were trained on synthetic data; real-data quality is unmeasured (`scripts/evaluate_ranking.py` is provided for labelled data).
- Entity extraction (names, companies, institutions) is regex/heuristic based.
- Access tokens are stored in browser `localStorage` and cannot be revoked before they expire.
- Resumes are stored on a local volume without application-level encryption; use encrypted storage in production.
- Background work runs in-process (a simple `background_tasks` table exists); there is no distributed worker queue.
- No MFA or CAPTCHA; no automatic data-retention jobs beyond token cleanup.
- `model_versions` is not yet populated by the training scripts.
- Rate limits are per client IP; behind a proxy configure `FORWARDED_ALLOW_IPS` correctly.
