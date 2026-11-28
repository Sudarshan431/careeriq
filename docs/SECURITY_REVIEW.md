# Security review (internal)

**This is a self-review plus automated checks. It is NOT a penetration test.** Commission an independent test before handling real users' data at scale.

## Automated checks run (2026-11-28)
- `pip-audit -r requirements.txt`: no known vulnerabilities at the time of the run.
- `npm audit --omit=dev`: 0 vulnerabilities after upgrading `react-router-dom` to v7 (the 6.x line carried an advisory; this app is a client-side SPA with no SSR, so the advisory was low-risk, but it is now clean).
- Secret scan of the repo for key-shaped strings: none found. `.env*` is git-ignored (except the `.example` files); uploaded resumes are git-ignored.
- Full backend suite on PostgreSQL, Playwright end-to-end flows on the real stack (see status file).

## Controls in place
Authentication: JWT access tokens (30 min) + rotating hashed refresh tokens with reuse detection; lockout after 5 failures; timing-equalised login for unknown emails; password reset links single-use and short-lived; reset/change revokes all sessions; email verification (enforceable).
Authorization: RBAC + ownership checks on every resource; 404 instead of 403 for others' resources; recruiter scoping; chat limited to related candidate/recruiter pairs.
Input: Pydantic validation everywhere, body-size limits, upload type/size checks, strict schemas for AI tool calls.
AI safety: read-only tools only; the LLM cannot reach SQL/shell/filesystem/URLs; system prompt and secrets never returned; retrieval-time authorization for RAG.
Transport/headers: CSP-style and standard security headers, CORS allow-list, HSTS to be set at the TLS terminator.
Abuse: per-IP rate limits (Redis-backed when `REDIS_URL` is set), stricter on auth endpoints.

## Known limitations / residual risks
- Tokens are stored in `localStorage` (readable by any script that runs on the page, i.e. XSS impact is higher than with httpOnly cookies). Mitigations: no `innerHTML`, safe Markdown renderer, strict headers, short access-token life. Moving to httpOnly cookies + CSRF protection is a possible hardening step.
- Access tokens cannot be revoked individually before they expire (max 30 min).
- Rate limiting is per client IP; behind a proxy ensure `FORWARDED_ALLOW_IPS` is correct or all users share one bucket.
- No CAPTCHA/MFA. Email is the only account-recovery channel.
- Resumes are not encrypted at the application layer.
- No WAF, no intrusion detection, no formal threat model, no independent pentest.
- LLM output is untrusted text: rendered through the safe Markdown renderer only.
