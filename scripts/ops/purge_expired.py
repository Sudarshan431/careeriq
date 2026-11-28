"""Housekeeping: delete expired/used auth tokens (they only accumulate). Safe to run daily from cron / a scheduled job.
Usage: python scripts/ops/purge_expired.py [--grace-days 7]"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sqlalchemy import delete, or_

from app.db.models.auth_token import OneTimeToken, RefreshToken
from app.db.session import SessionLocal


def purge(db, grace_days: int = 7) -> dict:
    cutoff = datetime.now(timezone.utc) - timedelta(days=grace_days)
    r = db.execute(delete(RefreshToken).where(or_(RefreshToken.expires_at < cutoff, RefreshToken.revoked_at < cutoff))).rowcount
    o = db.execute(delete(OneTimeToken).where(or_(OneTimeToken.expires_at < cutoff, OneTimeToken.used_at < cutoff))).rowcount
    db.commit()
    return {"refresh_tokens": r, "one_time_tokens": o}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--grace-days", type=int, default=7)
    with SessionLocal() as session:
        print(purge(session, ap.parse_args().grace_days))
