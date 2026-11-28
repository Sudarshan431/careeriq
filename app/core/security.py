"""Security helpers (pure functions so they are unit-testable without FastAPI)."""
from __future__ import annotations

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    "Cache-Control": "no-store",
}
INSECURE_JWT_DEFAULT = "insecure-dev-secret-key-change-me"
MIN_SECRET_LENGTH = 32

# path prefix -> (max_requests, window_seconds)
RATE_LIMITED_PREFIXES = {
    "/api/v1/auth/login": (10, 60.0),
    "/api/v1/auth/register": (10, 60.0),
    "/api/v1/auth/refresh": (30, 60.0),
    "/api/v1/auth/password/": (5, 60.0),
    "/api/v1/auth/email/": (5, 60.0),
    "/api/v1/agent/chat": (20, 60.0),
    "/api/v1/assistant/chat": (20, 60.0),
    "/api/v1/chat/": (60, 60.0),
    "/api/v1/account/delete": (3, 60.0),
}
DEFAULT_MAX_BODY_BYTES = 1_000_000
UPLOAD_MAX_BODY_BYTES = 10_000_000  # resume uploads


def startup_secret_problems(jwt_secret: str) -> list[str]:
    """Returns human-readable problems (never the secret itself). The caller decides: abort in production, warn in development."""
    problems = []
    if jwt_secret == INSECURE_JWT_DEFAULT:
        problems.append("JWT_SECRET_KEY is the insecure development default.")
    elif len(jwt_secret) < MIN_SECRET_LENGTH:
        problems.append(f"JWT_SECRET_KEY is shorter than {MIN_SECRET_LENGTH} characters.")
    return problems


def body_limit_for(path: str) -> int:
    return UPLOAD_MAX_BODY_BYTES if "/resume" in path else DEFAULT_MAX_BODY_BYTES


def rate_limit_rule(path: str):
    for prefix, rule in RATE_LIMITED_PREFIXES.items():
        if path.startswith(prefix):
            return prefix, rule
    return None
