from __future__ import annotations

import hashlib
from uuid import uuid4

from commute_sentinel.application.ports import (
    FetchContext,
    SourceAdapter,
    SourceNormalizer,
)
from commute_sentinel.domain.enums import IngestionRunStatus, SourceKey, SourceStatus
from commute_sentinel.domain.exceptions import SchemaValidationError, SourceFetchError
from commute_sentinel.domain.ids import utc_now
from commute_sentinel.domain.models import SourceHealth
from commute_sentinel.observability.logging import get_logger
from commute_sentinel.observability.metrics import EVENTS_NORMALIZED, SOURCE_ERRORS, SOURCE_LATENCY

logger = get_logger(__name__)


class IngestionService:
    def __init__(
        self,
        *,
        adapters: dict[SourceKey, SourceAdapter],
        normalizers: dict[SourceKey, SourceNormalizer],
        event_repo: object,
        health_repo: object,
        dead_letter_repo: object,
    ) -> None:
        self._adapters = adapters
        self._normalizers = normalizers
        self._event_repo = event_repo
        self._health_repo = health_repo
        self._dead_letter_repo = dead_letter_repo

    async def run_source(
        self,
        source: SourceKey,
        *,
        correlation_id: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        agency_ids: tuple[str, ...] = (),
    ) -> dict[str, object]:
        correlation = correlation_id or str(uuid4())
        adapter = self._adapters.get(source)
        normalizer = self._normalizers.get(source)
        if adapter is None or normalizer is None:
            raise SourceFetchError(f"No adapter/normalizer for {source}", retryable=False)

        started = utc_now()
        context = FetchContext(
            correlation_id=correlation,
            requested_at=started,
            agency_ids=agency_ids,
            latitude=latitude,
            longitude=longitude,
        )
        try:
            with SOURCE_LATENCY.labels(source=source.value).time():
                raw = await adapter.fetch(context)
            events = normalizer.normalize(raw)
            inserted = await self._event_repo.save_events(events)  # type: ignore[attr-defined]
            EVENTS_NORMALIZED.labels(source=source.value).inc(len(events))
            age = None
            if raw.source_timestamp is not None:
                age = int((utc_now() - raw.source_timestamp).total_seconds())
            status = SourceStatus.HEALTHY
            if age is not None and age > 300:
                status = SourceStatus.STALE
            await self._health_repo.upsert(  # type: ignore[attr-defined]
                SourceHealth(
                    source=source,
                    status=status,
                    last_success_at=utc_now(),
                    feed_age_seconds=age,
                    error_category=None,
                    message=None,
                )
            )
            return {
                "source": source.value,
                "status": IngestionRunStatus.SUCCEEDED.value,
                "events_normalized": len(events),
                "events_inserted": inserted,
                "correlation_id": correlation,
                "duration_ms": int((utc_now() - started).total_seconds() * 1000),
                "payload_sha256": hashlib.sha256(raw.payload).hexdigest(),
            }
        except SchemaValidationError as exc:
            SOURCE_ERRORS.labels(source=source.value, category="schema").inc()
            await self._dead_letter_repo.save(  # type: ignore[attr-defined]
                source=source,
                reason=exc.message,
                payload_ref=None,
                details=exc.details,
            )
            await self._health_repo.upsert(  # type: ignore[attr-defined]
                SourceHealth(
                    source=source,
                    status=SourceStatus.INVALID_PAYLOAD,
                    last_success_at=None,
                    feed_age_seconds=None,
                    error_category="schema",
                    message=exc.message,
                )
            )
            return {
                "source": source.value,
                "status": IngestionRunStatus.FAILED.value,
                "error": exc.message,
                "correlation_id": correlation,
            }
        except Exception as exc:  # noqa: BLE001
            SOURCE_ERRORS.labels(source=source.value, category="fetch").inc()
            logger.exception("ingestion_failed", source=source.value)
            await self._health_repo.upsert(  # type: ignore[attr-defined]
                SourceHealth(
                    source=source,
                    status=SourceStatus.UNAVAILABLE,
                    last_success_at=None,
                    feed_age_seconds=None,
                    error_category="fetch",
                    message=str(exc),
                )
            )
            return {
                "source": source.value,
                "status": IngestionRunStatus.FAILED.value,
                "error": str(exc),
                "correlation_id": correlation,
            }

    async def run_all(
        self,
        sources: list[SourceKey],
        *,
        correlation_id: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        agency_ids: tuple[str, ...] = (),
    ) -> list[dict[str, object]]:
        results = []
        for source in sources:
            results.append(
                await self.run_source(
                    source,
                    correlation_id=correlation_id,
                    latitude=latitude,
                    longitude=longitude,
                    agency_ids=agency_ids,
                )
            )
        return results
