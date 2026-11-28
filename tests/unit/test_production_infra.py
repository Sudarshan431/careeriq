import json
import logging
import unittest

from app.core.logging_config import JsonFormatter
from app.core.rate_limit import RedisRateLimiter


class FakePipe:
    def __init__(self, store):
        self.store, self.ops = store, []

    def incr(self, k):
        self.ops.append(("incr", k))

    def expire(self, k, ttl):
        self.ops.append(("expire", k, ttl))

    def execute(self):
        out = []
        for op in self.ops:
            if op[0] == "incr":
                self.store[op[1]] = self.store.get(op[1], 0) + 1
                out.append(self.store[op[1]])
            else:
                out.append(True)
        return out


class FakeRedis:
    def __init__(self):
        self.store = {}

    def pipeline(self):
        return FakePipe(self.store)


class BrokenRedis:
    def pipeline(self):
        raise ConnectionError("down")


class TestRedisRateLimiter(unittest.TestCase):
    def test_limit_is_shared_through_the_store(self):
        r = FakeRedis()
        a = RedisRateLimiter(r, "login", 3, 60, clock=lambda: 1000.0)
        b = RedisRateLimiter(r, "login", 3, 60, clock=lambda: 1000.0)  # a second "worker"
        results = [a.allow("1.2.3.4")[0], b.allow("1.2.3.4")[0], a.allow("1.2.3.4")[0], b.allow("1.2.3.4")[0]]
        self.assertEqual(results, [True, True, True, False])
        allowed, retry = a.allow("1.2.3.4")
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry, 1)

    def test_keys_are_independent_and_window_resets(self):
        r = FakeRedis()
        t = [1000.0]
        lim = RedisRateLimiter(r, "x", 1, 60, clock=lambda: t[0])
        self.assertTrue(lim.allow("a")[0])
        self.assertFalse(lim.allow("a")[0])
        self.assertTrue(lim.allow("b")[0])
        t[0] += 61
        self.assertTrue(lim.allow("a")[0])

    def test_redis_outage_fails_open_to_local_limiter(self):
        lim = RedisRateLimiter(BrokenRedis(), "x", 2, 60)
        self.assertTrue(lim.allow("a")[0])
        self.assertTrue(lim.allow("a")[0])
        self.assertFalse(lim.allow("a")[0])  # still limited locally, no exception


class TestJsonFormatter(unittest.TestCase):
    def test_emits_valid_json_with_request_id(self):
        rec = logging.LogRecord("n", logging.INFO, __file__, 1, "hello %s", ("x",), None)
        rec.request_id = "abc123"
        out = json.loads(JsonFormatter().format(rec))
        self.assertEqual((out["message"], out["request_id"], out["level"]), ("hello x", "abc123", "INFO"))


class TestWarmup(unittest.TestCase):
    def test_disabled_in_tests_counts_as_ready(self):
        from app.core import warmup
        self.assertTrue(warmup.is_ready())


if __name__ == "__main__":
    unittest.main()
