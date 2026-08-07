from __future__ import annotations

import json

from commute_sentinel.application.ports import FetchContext, RawSourceResult
from commute_sentinel.domain.enums import EntityType, EventSeverity, SourceKey
from commute_sentinel.domain.ids import deterministic_event_id, utc_now
from commute_sentinel.domain.models import DEFAULT_FRESHNESS, CanonicalEvent, EventQuality


class SyntheticDelayAdapter:
    source = SourceKey.SYNTHETIC

    def __init__(self, *, delay_seconds: int = 0, cancelled: bool = False) -> None:
        self.delay_seconds = delay_seconds
        self.cancelled = cancelled

    async def fetch(self, context: FetchContext) -> RawSourceResult:
        payload = {
            "delay_seconds": self.delay_seconds,
            "cancelled": self.cancelled,
            "route_id": "BA:Yellow",
            "trip_id": "SYNTH-TRIP-1",
            "stop_id": "BA:EMBR",
            "agency_id": "BA",
        }
        body = json.dumps(payload).encode("utf-8")
        return RawSourceResult(
            source=self.source,
            fetched_at=utc_now(),
            content_type="application/json",
            payload=body,
            http_status=200,
            headers={},
            source_timestamp=utc_now(),
        )


class SyntheticDelayNormalizer:
    source = SourceKey.SYNTHETIC

    def normalize(self, raw: RawSourceResult) -> list[CanonicalEvent]:
        data = json.loads(raw.payload.decode("utf-8"))
        now = utc_now()
        delay = int(data.get("delay_seconds", 0))
        cancelled = bool(data.get("cancelled", False))
        entity = EntityType.TRIP_CANCELLATION if cancelled else EntityType.TRIP_UPDATE
        event_id = deterministic_event_id(
            self.source.value,
            str(data.get("trip_id")),
            entity.value,
            str(delay),
            str(cancelled),
        )
        policy = DEFAULT_FRESHNESS[self.source]
        age = 0
        return [
            CanonicalEvent(
                event_id=event_id,
                source=self.source,
                source_entity_id=str(data.get("trip_id")),
                source_timestamp=raw.source_timestamp,
                observed_at=now,
                received_at=now,
                entity_type=entity,
                agency_ids=(str(data.get("agency_id", "BA")),),
                route_ids=(str(data.get("route_id", "")),),
                trip_ids=(str(data.get("trip_id", "")),),
                stop_ids=(str(data.get("stop_id", "")),),
                corridor_ids=(),
                geometry=None,
                severity=EventSeverity.MAJOR
                if delay >= 600 or cancelled
                else EventSeverity.MODERATE,
                payload={
                    "delay_seconds": delay,
                    "cancelled": cancelled,
                },
                quality=EventQuality(
                    schema_valid=True,
                    is_stale=age > policy.stale_age_seconds,
                    age_seconds=age,
                    confidence=1.0,
                    warnings=(),
                ),
            )
        ]
