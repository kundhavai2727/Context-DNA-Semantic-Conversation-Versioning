from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def now_ist_iso() -> str:
    """Return current time in IST as ISO-8601 with explicit +05:30 offset."""
    return datetime.now(IST).isoformat(timespec="seconds")


def to_ist_iso(ts: str) -> str:
    """Normalize any ISO-8601 timestamp (including Z or another offset) to IST."""
    normalized = ts.replace("Z", "+00:00") if ts.endswith("Z") else ts
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        # Treat naive strings as UTC only if no offset was supplied, then convert.
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST).isoformat(timespec="seconds")