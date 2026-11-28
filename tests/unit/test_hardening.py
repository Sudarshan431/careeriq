import unittest

from app.core import metrics
from app.core.rate_limit import RateLimiter
from app.core.security import (DEFAULT_MAX_BODY_BYTES, INSECURE_JWT_DEFAULT, SECURITY_HEADERS, UPLOAD_MAX_BODY_BYTES,
                               body_limit_for, rate_limit_rule, startup_secret_problems)


class RateLimiterTests(unittest.TestCase):
    def test_blocks_after_limit_and_recovers(self):
        t = [0.0]
        rl = RateLimiter(3, 60, clock=lambda: t[0])
        self.assertTrue(all(rl.allow("a")[0] for _ in range(3)))
        ok, retry = rl.allow("a")
        self.assertFalse(ok)
        self.assertGreaterEqual(retry, 1)
        t[0] = 61
        self.assertTrue(rl.allow("a")[0])

    def test_keys_are_independent(self):
        rl = RateLimiter(1, 60, clock=lambda: 0.0)
        self.assertTrue(rl.allow("a")[0])
        self.assertTrue(rl.allow("b")[0])
        self.assertFalse(rl.allow("a")[0])


class SecurityTests(unittest.TestCase):
    def test_default_secret_flagged_and_not_echoed(self):
        probs = startup_secret_problems(INSECURE_JWT_DEFAULT)
        self.assertTrue(probs)
        self.assertNotIn(INSECURE_JWT_DEFAULT, " ".join(probs))

    def test_short_secret_flagged_strong_ok(self):
        self.assertTrue(startup_secret_problems("short"))
        self.assertEqual(startup_secret_problems("x" * 40), [])

    def test_rules(self):
        self.assertIsNotNone(rate_limit_rule("/api/v1/auth/login"))
        self.assertIsNotNone(rate_limit_rule("/api/v1/agent/chat"))
        self.assertIsNone(rate_limit_rule("/health"))
        self.assertEqual(body_limit_for("/api/v1/resume/analyze"), UPLOAD_MAX_BODY_BYTES)
        self.assertEqual(body_limit_for("/api/v1/agent/chat"), DEFAULT_MAX_BODY_BYTES)

    def test_headers(self):
        self.assertEqual(SECURITY_HEADERS["X-Content-Type-Options"], "nosniff")
        self.assertEqual(SECURITY_HEADERS["X-Frame-Options"], "DENY")


class MetricsTests(unittest.TestCase):
    def test_render(self):
        metrics.reset()
        metrics.record_request("GET", "/health", 200, 0.01)
        metrics.record_request("GET", "/health", 503, 0.03)
        out = metrics.render()
        self.assertIn('careeriq_http_requests_total{method="GET",route="/health",status="2xx"} 1', out)
        self.assertIn('status="5xx"} 1', out)
        self.assertIn('duration_seconds_count{method="GET",route="/health"} 2', out)
        metrics.reset()


if __name__ == "__main__":
    unittest.main()
