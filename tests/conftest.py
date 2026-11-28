import os
import sys
from pathlib import Path

# Test suites register many users from one client IP; the per-IP auth rate limiter
# (covered separately by unit tests) would otherwise return 429. Must be set before app import.
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("WARM_MODELS_ON_STARTUP", "false")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
