# CareerIQ production runbook

Status: the code, migrations, Dockerfiles and compose file are in place and tested as described in `CAREERIQ_2_STATUS.md`.
**Nothing here has been deployed to a cloud environment yet.** Work through the checklist on a staging environment first.

## 1. Pre-launch checklist
- [ ] `.env.production` created from `.env.production.example`; **never committed**. `JWT_SECRET_KEY` is a fresh 48+ char random value.
- [ ] `DEBUG=false` (the app refuses to start with a default/weak JWT secret when debug is off).
- [ ] Gemini API key created **for production only**, restricted in Google AI Studio/Cloud, with a spending/quota limit. Any key ever pasted into chat, tickets or git is revoked.
- [ ] SMTP configured (password reset / verification need it) and `REQUIRE_EMAIL_VERIFICATION=true`. Send a real reset email to yourself.
- [ ] TLS terminates in front of the `web` container (load balancer/ingress); HSTS enabled there. `CORS_ORIGINS` = your exact https origin.
- [ ] `docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build` succeeds; `GET /health/ready` is 200.
- [ ] Backups scheduled and a **restore has been rehearsed** (section 4).
- [ ] Load test run on staging (`scripts/load_test.py`) and numbers recorded.
- [ ] Decide privacy/retention policy (`PRIVACY_AND_RETENTION.md`) and publish a privacy notice.

## 2. Secrets
Local/compose: env file with `chmod 600`, outside the repo. Cloud: use the platform secret store (AWS Secrets Manager / SSM
Parameter Store, GCP Secret Manager, Azure Key Vault, Kubernetes Secrets with encryption at rest) and inject as environment
variables; do not bake into images. Rotation: generate new value -> update store -> redeploy. Rotating `JWT_SECRET_KEY`
signs everyone out (acceptable). A leaked Gemini key: revoke in Google, create a new one, redeploy.

## 3. Deploy / release
1. `git pull`; `docker compose ... build`.
2. `docker compose ... run --rm migrate` (one-shot `alembic upgrade head`; compose also runs it automatically before `backend`).
3. `docker compose ... up -d backend web`.
4. Smoke test: `/health/ready`, login, one assistant question.
Rollback: redeploy previous image; for schema, `alembic downgrade <rev>` only if the migration is reversible and you have a backup. Take a backup before every release.

Scaling notes: set `REDIS_URL` so rate limits are shared across workers/instances (without it each process counts separately and
the app logs that). Each worker loads the embedding model (~memory x workers). WebSocket nudges only reach clients connected to the
same process; the client's polling fallback covers the rest (full fan-out would need Redis pub/sub - not implemented).

## 4. Backups and restore
- Database: `scripts/ops/backup_db.sh` (pg_dump custom format, verified with `pg_restore --list`, retention via `RETAIN_DAYS`). Schedule daily (cron/EventBridge/Cloud Scheduler) and copy off-host. Prefer managed PostgreSQL with point-in-time recovery in production.
- Resume files: volume `resumes` (`/app/data/resumes`) - back up separately (tar to object storage), or move uploads to S3-compatible storage.
- Restore drill (do quarterly): restore into an **empty** database with `scripts/ops/restore_db.sh <dump>`, run `alembic upgrade head`, log in, open a resume. `restore_db.sh` refuses non-empty targets unless `FORCE=1`.
- Housekeeping: `python scripts/ops/purge_expired.py` daily removes expired/used auth tokens.

## 5. Monitoring and alerting
- Logs: `LOG_FORMAT=json` -> one JSON object per line with `request_id`; ship container stdout to CloudWatch/Loki/ELK. Every error response carries the same `request_id` the user sees - ask users for it.
- Metrics: `GET /metrics` (Prometheus text). Keep it **internal-only** (do not expose through the public proxy).
- Suggested alerts: `/health/ready` failing > 2 min; 5xx rate > 2% for 5 min; p95 latency > 2 s; `MODEL_NOT_AVAILABLE` rate rising (Gemini); disk > 80%; backup job missing for 26 h; many `ACCOUNT_LOCKED` events (credential stuffing).
- No alerting stack is bundled; these need to be configured in your monitoring tool.

## 6. Incident playbooks
**AI assistant "unavailable"** - check logs for `provider=gemini ... status=`. 503/timeout = Google overload: confirm `GEMINI_FALLBACK_MODEL` is set, consider switching `GEMINI_MODEL` to a stable GA model (verify names with the `/v1beta/openai/models` call). 400 = read the `reason=` text in the log. 401/403 = key revoked or restricted. 429 = quota. The app gives up after `GEMINI_TOTAL_TIMEOUT_SECONDS` (default 60).
**Users locked out** - lockout is 5 failures -> 15 min (`MAX_FAILED_LOGINS`, `LOCKOUT_MINUTES`). It clears itself; a password reset clears it immediately.
**Reset/verification emails not arriving** - look for `email_not_sent reason=smtp_not_configured` / `email_send_failed` in logs; check SMTP credentials, SPF/DKIM for `SMTP_FROM`.
**Suspected token theft** - reuse of a rotated refresh token revokes that whole session family automatically. For a user: they can "change password" (revokes all sessions) or you can delete their refresh tokens. Access tokens live `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` (default 30) and cannot be revoked individually.
**Database down** - `/health/ready` returns 503; restart/failover; restore from backup if corrupted.
