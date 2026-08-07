from __future__ import annotations

from datetime import UTC, datetime

from commute_sentinel.application.ports import FetchContext, RawSourceResult
from commute_sentinel.domain.enums import EventSeverity, SourceKey
from commute_sentinel.domain.ids import deterministic_event_id, utc_now
from commute_sentinel.domain.models import DEFAULT_FRESHNESS, CanonicalEvent, EventQuality

try:
    from google.transit import gtfs_realtime_pb2
except ImportError:  # pragma: no cover
    gtfs_realtime_pb2 = None  # type: ignore[assignment]


class Sf511GtfsRtClient:
    def __init__(self, *, base_url: str, api_key: str, http_client: object) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._http = http_client

    async def fetch_trip_updates(self, agency: str) -> RawSourceResult:
        return await self._fetch("transit/tripupdates", agency)

    async def fetch_service_alerts(self, agency: str) -> RawSourceResult:
        return await self._fetch("transit/servicealerts", agency)

    async def _fetch(self, path: str, agency: str) -> RawSourceResult:
        if not self._api_key:
            # Allow offline/dev without key — empty feed
            return RawSourceResult(
                source=SourceKey.SF511_TRIP_UPDATES
                if "trip" in path
                else SourceKey.SF511_SERVICE_ALERTS,
                fetched_at=utc_now(),
                content_type="application/x-protobuf",
                payload=b"",
                http_status=200,
                headers={},
                source_timestamp=utc_now(),
            )
        url = f"{self._base_url}/{path}"
        params = {"api_key": self._api_key, "agency": agency}
        response = await self._http.get(url, params=params, timeout=30.0)  # type: ignore[attr-defined]
        response.raise_for_status()
        source = SourceKey.SF511_TRIP_UPDATES if "trip" in path else SourceKey.SF511_SERVICE_ALERTS
        return RawSourceResult(
            source=source,
            fetched_at=utc_now(),
            content_type=response.headers.get("content-type", "application/x-protobuf"),
            payload=response.content,
            http_status=response.status_code,
            headers=dict(response.headers),
            source_timestamp=None,
        )


class Sf511TripUpdatesAdapter:
    source = SourceKey.SF511_TRIP_UPDATES

    def __init__(self, client: Sf511GtfsRtClient, *, agency: str = "RG") -> None:
        self._client = client
        self._agency = agency

    async def fetch(self, context: FetchContext) -> RawSourceResult:
        agency = context.agency_ids[0] if context.agency_ids else self._agency
        return await self._client.fetch_trip_updates(agency)


class Sf511ServiceAlertsAdapter:
    source = SourceKey.SF511_SERVICE_ALERTS

    def __init__(self, client: Sf511GtfsRtClient, *, agency: str = "RG") -> None:
        self._client = client
        self._agency = agency

    async def fetch(self, context: FetchContext) -> RawSourceResult:
        agency = context.agency_ids[0] if context.agency_ids else self._agency
        return await self._client.fetch_service_alerts(agency)


def _parse_feed(payload: bytes):  # type: ignore[no-untyped-def]
    if gtfs_realtime_pb2 is None:
        raise RuntimeError("gtfs-realtime-bindings not installed")
    feed = gtfs_realtime_pb2.FeedMessage()
    if payload:
        feed.ParseFromString(payload)
    return feed


def _header_timestamp(feed) -> datetime | None:  # type: ignore[no-untyped-def]
    if feed.header.HasField("timestamp") and feed.header.timestamp:
        return datetime.fromtimestamp(feed.header.timestamp, tz=UTC)
    return None


def _quality(source: SourceKey, source_ts: datetime | None, received: datetime) -> EventQuality:
    policy = DEFAULT_FRESHNESS[source]
    if source_ts is None:
        return EventQuality(
            True, True, policy.stale_age_seconds, 0.5, ("missing_header_timestamp",)
        )
    age = int((received - source_ts).total_seconds())
    if age < 0:
        return EventQuality(True, True, abs(age), 0.4, ("future_header_timestamp",))
    stale = age > policy.stale_age_seconds
    confidence = 1.0
    warnings: list[str] = []
    if age > policy.warning_age_seconds:
        warnings.append("feed_age_warning")
        confidence = 0.7
    if stale:
        warnings.append("feed_stale")
        confidence = 0.4
    return EventQuality(True, stale, age, confidence, tuple(warnings))


class Sf511TripUpdatesNormalizer:
    source = SourceKey.SF511_TRIP_UPDATES

    def normalize(self, raw: RawSourceResult) -> list[CanonicalEvent]:
        if not raw.payload:
            return []
        feed = _parse_feed(raw.payload)
        source_ts = _header_timestamp(feed) or raw.source_timestamp
        received = raw.fetched_at
        quality = _quality(self.source, source_ts, received)
        events: list[CanonicalEvent] = []
        for entity in feed.entity:
            if not entity.HasField("trip_update"):
                continue
            tu = entity.trip_update
            trip = tu.trip
            trip_id = trip.trip_id or entity.id
            route_id = trip.route_id or ""
            agency = ""
            # Prefer delay from stop_time_update
            delay = 0
            stop_ids: list[str] = []
            cancelled = trip.schedule_relationship == 3  # CANCELED
            for stu in tu.stop_time_update:
                if stu.stop_id:
                    stop_ids.append(stu.stop_id)
                if stu.HasField("arrival") and stu.arrival.HasField("delay"):
                    delay = max(delay, int(stu.arrival.delay))
                if stu.HasField("departure") and stu.departure.HasField("delay"):
                    delay = max(delay, int(stu.departure.delay))
                if stu.schedule_relationship == 3:
                    cancelled = True
            from commute_sentinel.domain.enums import EntityType

            entity_type = EntityType.TRIP_CANCELLATION if cancelled else EntityType.TRIP_UPDATE
            event_id = deterministic_event_id(
                self.source.value, entity.id or trip_id, entity_type.value, str(delay)
            )
            events.append(
                CanonicalEvent(
                    event_id=event_id,
                    source=self.source,
                    source_entity_id=entity.id or trip_id,
                    source_timestamp=source_ts,
                    observed_at=received,
                    received_at=received,
                    entity_type=entity_type,
                    agency_ids=(agency,) if agency else (),
                    route_ids=(route_id,) if route_id else (),
                    trip_ids=(trip_id,) if trip_id else (),
                    stop_ids=tuple(stop_ids),
                    corridor_ids=(),
                    geometry=None,
                    severity=EventSeverity.CRITICAL
                    if cancelled
                    else (EventSeverity.MAJOR if delay >= 600 else EventSeverity.MODERATE),
                    payload={"delay_seconds": delay, "cancelled": cancelled},
                    quality=quality,
                )
            )
        return events


class Sf511ServiceAlertsNormalizer:
    source = SourceKey.SF511_SERVICE_ALERTS

    def normalize(self, raw: RawSourceResult) -> list[CanonicalEvent]:
        if not raw.payload:
            return []
        feed = _parse_feed(raw.payload)
        source_ts = _header_timestamp(feed) or raw.source_timestamp
        received = raw.fetched_at
        quality = _quality(self.source, source_ts, received)
        events: list[CanonicalEvent] = []
        from commute_sentinel.domain.enums import EntityType

        for entity in feed.entity:
            if not entity.HasField("alert"):
                continue
            alert = entity.alert
            route_ids: list[str] = []
            stop_ids: list[str] = []
            trip_ids: list[str] = []
            agency_ids: list[str] = []
            for informed in alert.informed_entity:
                if informed.route_id:
                    route_ids.append(informed.route_id)
                if informed.stop_id:
                    stop_ids.append(informed.stop_id)
                if informed.trip.trip_id:
                    trip_ids.append(informed.trip.trip_id)
                if informed.agency_id:
                    agency_ids.append(informed.agency_id)
            header_text = ""
            if alert.header_text.translation:
                header_text = alert.header_text.translation[0].text
            description = ""
            if alert.description_text.translation:
                description = alert.description_text.translation[0].text
            event_id = deterministic_event_id(self.source.value, entity.id, "service_alert")
            events.append(
                CanonicalEvent(
                    event_id=event_id,
                    source=self.source,
                    source_entity_id=entity.id,
                    source_timestamp=source_ts,
                    observed_at=received,
                    received_at=received,
                    entity_type=EntityType.SERVICE_ALERT,
                    agency_ids=tuple(agency_ids),
                    route_ids=tuple(route_ids),
                    trip_ids=tuple(trip_ids),
                    stop_ids=tuple(stop_ids),
                    corridor_ids=(),
                    geometry=None,
                    severity=EventSeverity.MODERATE,
                    payload={
                        "header": header_text,
                        "description": description,
                        "cause": int(alert.cause) if alert.HasField("cause") else None,
                        "effect": int(alert.effect) if alert.HasField("effect") else None,
                    },
                    quality=quality,
                )
            )
        return events
