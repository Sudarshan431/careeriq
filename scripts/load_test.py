"""Small dependency-free load test (httpx + threads). Registers N users, logs in, then hammers read endpoints.

Usage:  python scripts/load_test.py --base-url http://localhost:8000 --users 20 --seconds 20
Prints requests/s, p50/p95/p99 latency and error counts per endpoint. NOT a substitute for testing on production-like
hardware: run it against staging, with RATE_LIMIT_ENABLED=false or from several IPs (the limiter is per IP).
"""
from __future__ import annotations

import argparse
import statistics
import threading
import time
import uuid
from collections import defaultdict

import httpx

PW = "LoadTest123"


def pct(sorted_vals, p):
    return sorted_vals[min(len(sorted_vals) - 1, int(len(sorted_vals) * p))] if sorted_vals else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--seconds", type=int, default=20)
    a = ap.parse_args()

    lat, errs, lock = defaultdict(list), defaultdict(int), threading.Lock()
    stop_at = time.monotonic() + a.seconds

    def record(name, started, ok):
        with lock:
            lat[name].append((time.monotonic() - started) * 1000)
            if not ok:
                errs[name] += 1

    def worker():
        with httpx.Client(base_url=a.base_url, timeout=30) as c:
            email = f"load-{uuid.uuid4().hex[:10]}@example.com"
            c.post("/api/v1/auth/register", json={"email": email, "password": PW, "full_name": "Load Tester"})
            r = c.post("/api/v1/auth/login", json={"email": email, "password": PW})
            if r.status_code != 200:
                record("login", time.monotonic(), False)
                return
            h = {"Authorization": f"Bearer {r.json()['access_token']}"}
            while time.monotonic() < stop_at:
                for name, path in (("me", "/api/v1/auth/me"), ("jobs", "/api/v1/jobs"), ("profile", "/api/v1/account/profile"), ("health", "/health/ready")):
                    t = time.monotonic()
                    try:
                        ok = c.get(path, headers=h).status_code < 400
                    except httpx.HTTPError:
                        ok = False
                    record(name, t, ok)

    threads = [threading.Thread(target=worker) for _ in range(a.users)]
    t0 = time.monotonic()
    [t.start() for t in threads]
    [t.join() for t in threads]
    elapsed = time.monotonic() - t0
    total = sum(len(v) for v in lat.values())
    print(f"{total} requests in {elapsed:.1f}s = {total / elapsed:.0f} req/s with {a.users} concurrent users")
    print(f"{'endpoint':<10}{'n':>7}{'errors':>8}{'p50 ms':>9}{'p95 ms':>9}{'p99 ms':>9}")
    for name, vals in sorted(lat.items()):
        s = sorted(vals)
        print(f"{name:<10}{len(s):>7}{errs[name]:>8}{statistics.median(s):>9.1f}{pct(s, .95):>9.1f}{pct(s, .99):>9.1f}")


if __name__ == "__main__":
    main()
