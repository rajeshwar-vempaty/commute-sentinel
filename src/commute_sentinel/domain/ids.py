from __future__ import annotations

import hashlib
from datetime import UTC, datetime


def utc_now() -> datetime:
    return datetime.now(UTC)


ensure_aware = utc_now  # alias used in docs


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("Naive datetime is not allowed; use timezone-aware UTC values")
    return value.astimezone(UTC)


def deterministic_event_id(*parts: str) -> str:
    material = "|".join(parts)
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]
    return f"evt_{digest}"


def evidence_fingerprint(parts: tuple[str, ...]) -> str:
    material = "|".join(sorted(parts))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()
