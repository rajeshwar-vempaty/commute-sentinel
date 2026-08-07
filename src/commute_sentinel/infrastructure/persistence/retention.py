"""Retention purge helpers for production hardening."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from commute_sentinel.domain.ids import utc_now
from commute_sentinel.infrastructure.persistence.models import (
    CanonicalEventRow,
    CommuteAssessmentRow,
    RawSourcePayloadRow,
)
from commute_sentinel.observability.logging import get_logger

logger = get_logger(__name__)


async def purge_expired(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    raw_days: int,
    event_days: int,
    assessment_days: int,
) -> dict[str, int]:
    now = utc_now()
    async with session_factory() as session:
        raw = await session.execute(
            delete(RawSourcePayloadRow).where(RawSourcePayloadRow.retention_until < now)
        )
        events = await session.execute(
            delete(CanonicalEventRow).where(
                CanonicalEventRow.created_at < now - timedelta(days=event_days)
            )
        )
        assessments = await session.execute(
            delete(CommuteAssessmentRow).where(
                CommuteAssessmentRow.created_at < now - timedelta(days=assessment_days)
            )
        )
        await session.commit()
        result = {
            "raw_deleted": raw.rowcount or 0,
            "events_deleted": events.rowcount or 0,
            "assessments_deleted": assessments.rowcount or 0,
        }
        logger.info("retention_purge", **result)
        return result
