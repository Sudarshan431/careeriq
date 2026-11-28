"""In-memory sliding-window rate limiter (pure, no deps). Per-process only: with multiple workers/instances each keeps its own counters, so effective limits scale with worker count. Use a shared store (e.g. Redis) behind this interface for strict global limits."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, max_requests: int, window_seconds: float, clock=time.monotonic):
        self.max_requests = max_requests
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, int]:
        """Returns (allowed, retry_after_seconds)."""
        now = self._clock()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.max_requests:
                return False, max(1, int(self.window - (now - q[0])) + 1)
            q.append(now)
            if len(self._hits) > 10000:  # bound memory: drop idle keys
                for k in [k for k, v in self._hits.items() if not v or now - v[-1] >= self.window]:
                    del self._hits[k]
            return True, 0


class RedisRateLimiter:
    """Fixed-window counter shared across workers/instances via Redis (INCR + EXPIRE).
    Fails OPEN (falls back to a per-process limiter) if Redis is unreachable, so a Redis outage
    degrades limiting precision instead of taking the API down. `client` is injectable for tests."""

    def __init__(self, client, prefix: str, max_requests: int, window_seconds: float, clock=time.time):
        self._client = client
        self._prefix = prefix
        self.max_requests = max_requests
        self.window = max(1, int(window_seconds))
        self._clock = clock
        self._fallback = RateLimiter(max_requests, window_seconds)

    def allow(self, key: str) -> tuple[bool, int]:
        window_id = int(self._clock() // self.window)
        redis_key = f"rl:{self._prefix}:{key}:{window_id}"
        try:
            pipe = self._client.pipeline()
            pipe.incr(redis_key)
            pipe.expire(redis_key, self.window + 1)
            count = int(pipe.execute()[0])
        except Exception:  # noqa: BLE001 - any Redis failure -> degrade, never 500
            return self._fallback.allow(key)
        if count > self.max_requests:
            retry = self.window - int(self._clock() % self.window)
            return False, max(1, retry)
        return True, 0


_redis_client = None
_redis_checked = False


def get_redis_client(url: str):
    """Lazy, cached. Returns None when no URL is set or the optional `redis` package is missing/unreachable."""
    global _redis_client, _redis_checked
    if _redis_checked:
        return _redis_client
    _redis_checked = True
    if not url:
        return None
    try:
        import redis  # optional dependency

        client = redis.Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)
        client.ping()
        _redis_client = client
    except Exception as exc:  # noqa: BLE001
        import logging

        logging.getLogger(__name__).warning("redis_unavailable (%s); using per-process rate limiting", type(exc).__name__)
        _redis_client = None
    return _redis_client


def build_limiter(prefix: str, max_requests: int, window_seconds: float, redis_url: str = ""):
    client = get_redis_client(redis_url)
    if client is not None:
        return RedisRateLimiter(client, prefix, max_requests, window_seconds)
    return RateLimiter(max_requests, window_seconds)
