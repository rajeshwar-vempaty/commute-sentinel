from __future__ import annotations

import json
import re

from commute_sentinel.application.ports import FetchContext, RawSourceResult
from commute_sentinel.domain.enums import EntityType, EventSeverity, SourceKey
from commute_sentinel.domain.ids import deterministic_event_id, utc_now
from commute_sentinel.domain.models import CanonicalEvent, EventQuality

_DIRECTION_SUFFIX = re.compile(
    r"\b(northbound|southbound|eastbound|westbound|nb|sb|eb|wb|n|s|e|w)\b",
    re.IGNORECASE,
)


def normalize_road_name(name: str) -> str:
    cleaned = _DIRECTION_SUFFIX.sub("", name)
    cleaned = cleaned.replace("-", " ")
    return " ".join(cleaned.casefold().split())


class Sf511TrafficClient:
    def __init__(self, *, base_url: str, api_key: str, http_client: object) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._http = http_client

    async def events(self) -> RawSourceResult:
        if not self._api_key:
            return RawSourceResult(
                source=SourceKey.SF511_TRAFFIC,
                fetched_at=utc_now(),
                content_type="application/json",
                payload=json.dumps({"events": []}).encode(),
                http_status=200,
                headers={},
                source_timestamp=utc_now(),
            )
        url = f"{self._base_url}/traffic/events"
        response = await self._http.get(
            url, params={"api_key": self._api_key, "format": "json"}, timeout=30.0
        )  # type: ignore[attr-defined]
        response.raise_for_status()
        return RawSourceResult(
            source=SourceKey.SF511_TRAFFIC,
            fetched_at=utc_now(),
            content_type="application/json",
            payload=response.content,
            http_status=response.status_code,
            headers=dict(response.headers),
            source_timestamp=utc_now(),
        )

    async def wzdx(self) -> RawSourceResult:
        if not self._api_key:
            return RawSourceResult(
                source=SourceKey.SF511_WZDX,
                fetched_at=utc_now(),
                content_type="application/geo+json",
                payload=json.dumps({"features": []}).encode(),
                http_status=200,
                headers={},
                source_timestamp=utc_now(),
            )
        url = f"{self._base_url}/traffic/wzdx"
        response = await self._http.get(url, params={"api_key": self._api_key}, timeout=30.0)  # type: ignore[attr-defined]
        response.raise_for_status()
        return RawSourceResult(
            source=SourceKey.SF511_WZDX,
            fetched_at=utc_now(),
            content_type="application/geo+json",
            payload=response.content,
            http_status=response.status_code,
            headers=dict(response.headers),
            source_timestamp=utc_now(),
        )


class Sf511TrafficAdapter:
    source = SourceKey.SF511_TRAFFIC

    def __init__(self, client: Sf511TrafficClient) -> None:
        self._client = client

    async def fetch(self, context: FetchContext) -> RawSourceResult:
        return await self._client.events()


class Sf511WzdxAdapter:
    source = SourceKey.SF511_WZDX

    def __init__(self, client: Sf511TrafficClient) -> None:
        self._client = client

    async def fetch(self, context: FetchContext) -> RawSourceResult:
        return await self._client.wzdx()


class Sf511TrafficNormalizer:
    source = SourceKey.SF511_TRAFFIC

    def normalize(self, raw: RawSourceResult) -> list[CanonicalEvent]:
        data = json.loads(raw.payload.decode("utf-8"))
        events_raw = data.get("events", data if isinstance(data, list) else [])
        now = utc_now()
        out: list[CanonicalEvent] = []
        for item in events_raw:
            if not isinstance(item, dict):
                continue
            if str(item.get("status", "ACTIVE")).upper() not in {
                "ACTIVE",
                "ACTIVE".lower(),
                "active",
            }:
                # Open511 uses ACTIVE
                if str(item.get("status", "")).upper() != "ACTIVE":
                    continue
            event_id_src = str(item.get("id") or item.get("url") or "")
            roads = item.get("roads") or []
            road_names = []
            corridors = []
            for road in roads:
                if isinstance(road, dict):
                    name = str(road.get("name", ""))
                    road_names.append(name)
                    corridors.append(normalize_road_name(name))
                else:
                    road_names.append(str(road))
                    corridors.append(normalize_road_name(str(road)))
            severity_raw = str(item.get("severity", "UNKNOWN")).casefold()
            severity = {
                "minor": EventSeverity.MINOR,
                "moderate": EventSeverity.MODERATE,
                "major": EventSeverity.MAJOR,
                "severe": EventSeverity.SEVERE,
            }.get(severity_raw, EventSeverity.UNKNOWN)
            out.append(
                CanonicalEvent(
                    event_id=deterministic_event_id(self.source.value, event_id_src),
                    source=self.source,
                    source_entity_id=event_id_src,
                    source_timestamp=raw.source_timestamp,
                    observed_at=now,
                    received_at=now,
                    entity_type=EntityType.TRAFFIC_INCIDENT,
                    agency_ids=(),
                    route_ids=(),
                    trip_ids=(),
                    stop_ids=(),
                    corridor_ids=tuple(corridors),
                    geometry=item.get("geography") or item.get("geometry"),
                    severity=severity,
                    payload={
                        "headline": item.get("headline"),
                        "event_type": item.get("event_type"),
                        "roads": road_names,
                        "description": item.get("description"),
                    },
                    quality=EventQuality(True, False, 0, 0.8, ()),
                )
            )
        return out


class Sf511WzdxNormalizer:
    source = SourceKey.SF511_WZDX

    def normalize(self, raw: RawSourceResult) -> list[CanonicalEvent]:
        data = json.loads(raw.payload.decode("utf-8"))
        features = data.get("features", [])
        now = utc_now()
        out: list[CanonicalEvent] = []
        for feature in features:
            props = feature.get("properties", {})
            core = props.get("core_details", props)
            if not isinstance(core, dict):
                core = {}
            road_names = core.get("road_names") or []
            corridors = [normalize_road_name(str(n)) for n in road_names]
            entity_id = str(props.get("id") or feature.get("id") or core.get("event_name") or "")
            out.append(
                CanonicalEvent(
                    event_id=deterministic_event_id(self.source.value, entity_id),
                    source=self.source,
                    source_entity_id=entity_id,
                    source_timestamp=raw.source_timestamp,
                    observed_at=now,
                    received_at=now,
                    entity_type=EntityType.WORK_ZONE,
                    agency_ids=(),
                    route_ids=(),
                    trip_ids=(),
                    stop_ids=(),
                    corridor_ids=tuple(corridors),
                    geometry=feature.get("geometry"),
                    severity=EventSeverity.MODERATE,
                    payload={
                        "roads": [str(n) for n in road_names],
                        "description": core.get("description"),
                        "event_status": props.get("event_status") or core.get("event_status"),
                        "vehicle_impact": props.get("vehicle_impact"),
                    },
                    quality=EventQuality(True, False, 0, 0.75, ()),
                )
            )
        return out
