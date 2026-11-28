"""Minimal Prometheus-text-format metrics (hand-rolled; no prometheus_client dependency). Labels are limited to method, route template and status class -- never user ids, tokens or raw paths with ids."""
from __future__ import annotations

import threading

_lock = threading.Lock()
_requests: dict[tuple[str, str, str], int] = {}
_duration_sum: dict[tuple[str, str], float] = {}
_duration_count: dict[tuple[str, str], int] = {}


def record_request(method: str, route: str, status: int, seconds: float) -> None:
    key = (method, route, f"{status // 100}xx")
    with _lock:
        _requests[key] = _requests.get(key, 0) + 1
        k2 = (method, route)
        _duration_sum[k2] = _duration_sum.get(k2, 0.0) + seconds
        _duration_count[k2] = _duration_count.get(k2, 0) + 1


def render() -> str:
    lines = ["# TYPE careeriq_http_requests_total counter"]
    with _lock:
        for (m, r, s), n in sorted(_requests.items()):
            lines.append(f'careeriq_http_requests_total{{method="{m}",route="{r}",status="{s}"}} {n}')
        lines.append("# TYPE careeriq_http_request_duration_seconds summary")
        for (m, r), total in sorted(_duration_sum.items()):
            lines.append(f'careeriq_http_request_duration_seconds_sum{{method="{m}",route="{r}"}} {total:.6f}')
            lines.append(f'careeriq_http_request_duration_seconds_count{{method="{m}",route="{r}"}} {_duration_count[(m, r)]}')
    return "\n".join(lines) + "\n"


def reset() -> None:
    with _lock:
        _requests.clear(); _duration_sum.clear(); _duration_count.clear()
