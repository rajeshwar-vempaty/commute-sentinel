from __future__ import annotations

import json

from commute_sentinel.application.ports import FetchContext, RawSourceResult
from commute_sentinel.domain.enums import EntityType, EventSeverity, SourceKey
from commute_sentinel.domain.ids import deterministic_event_id, utc_now
from commute_sentinel.domain.models import CanonicalEvent, EventQuality


class NwsClient:
    def __init__(self, *, base_url: str, user_agent: str, http_client: object) -> None:
        self._base_url = base_url.rstrip("/")
        self._user_agent = user_agent
        self._http = http_client

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": self._user_agent,
            "Accept": "application/geo+json",
        }

    async def points(self, lat: float, lon: float) -> dict[str, object]:
        url = f"{self._base_url}/points/{lat},{lon}"
        response = await self._http.get(url, headers=self._headers(), timeout=30.0)  # type: ignore[attr-defined]
        response.raise_for_status()
        return response.json()

    async def get_json(self, url: str) -> dict[str, object]:
        response = await self._http.get(url, headers=self._headers(), timeout=30.0)  # type: ignore[attr-defined]
        response.raise_for_status()
        return response.json()

    async def active_alerts(self, lat: float, lon: float) -> dict[str, object]:
        url = f"{self._base_url}/alerts/active"
        response = await self._http.get(
            url,
            params={"point": f"{lat},{lon}"},
            headers=self._headers(),
            timeout=30.0,
        )  # type: ignore[attr-defined]
        response.raise_for_status()
        return response.json()


class NwsForecastAdapter:
    source = SourceKey.NWS_FORECAST

    def __init__(self, client: NwsClient, *, cache: object | None = None) -> None:
        self._client = client
        self._cache = cache

    async def fetch(self, context: FetchContext) -> RawSourceResult:
        lat = context.latitude
        lon = context.longitude
        if lat is None or lon is None:
            body = json.dumps({"periods": []}).encode()
            return RawSourceResult(
                source=self.source,
                fetched_at=utc_now(),
                content_type="application/json",
                payload=body,
                http_status=200,
                headers={},
                source_timestamp=utc_now(),
            )
        cache_key = f"nws:forecast:{round(lat, 3)}:{round(lon, 3)}"
        if self._cache is not None:
            cached = await self._cache.get_json(cache_key)  # type: ignore[attr-defined]
            if cached is not None:
                return RawSourceResult(
                    source=self.source,
                    fetched_at=utc_now(),
                    content_type="application/json",
                    payload=json.dumps(cached).encode(),
                    http_status=200,
                    headers={"x-cache": "hit"},
                    source_timestamp=utc_now(),
                )
        points = await self._client.points(lat, lon)
        props = points.get("properties", {}) if isinstance(points, dict) else {}
        hourly_url = props.get("forecastHourly") if isinstance(props, dict) else None
        if not hourly_url:
            data: dict[str, object] = {"periods": []}
        else:
            data = await self._client.get_json(str(hourly_url))
        if self._cache is not None:
            await self._cache.set_json(cache_key, data, ttl_seconds=1800)  # type: ignore[attr-defined]
        return RawSourceResult(
            source=self.source,
            fetched_at=utc_now(),
            content_type="application/json",
            payload=json.dumps(data).encode(),
            http_status=200,
            headers={},
            source_timestamp=utc_now(),
        )


class NwsAlertsAdapter:
    source = SourceKey.NWS_ALERTS

    def __init__(self, client: NwsClient) -> None:
        self._client = client

    async def fetch(self, context: FetchContext) -> RawSourceResult:
        lat = context.latitude
        lon = context.longitude
        if lat is None or lon is None:
            data: dict[str, object] = {"features": []}
        else:
            data = await self._client.active_alerts(lat, lon)
        return RawSourceResult(
            source=self.source,
            fetched_at=utc_now(),
            content_type="application/geo+json",
            payload=json.dumps(data).encode(),
            http_status=200,
            headers={},
            source_timestamp=utc_now(),
        )


class NwsForecastNormalizer:
    source = SourceKey.NWS_FORECAST

    def normalize(self, raw: RawSourceResult) -> list[CanonicalEvent]:
        data = json.loads(raw.payload.decode("utf-8"))
        props = data.get("properties", data)
        periods = props.get("periods", []) if isinstance(props, dict) else []
        if not periods:
            return []
        period = periods[0]
        precip = period.get("probabilityOfPrecipitation", {})
        value = precip.get("value") if isinstance(precip, dict) else None
        prob = (float(value) / 100.0) if value is not None else None
        now = utc_now()
        event_id = deterministic_event_id(
            self.source.value, str(period.get("startTime", "")), "forecast"
        )
        return [
            CanonicalEvent(
                event_id=event_id,
                source=self.source,
                source_entity_id=str(period.get("startTime", "period0")),
                source_timestamp=raw.source_timestamp,
                observed_at=now,
                received_at=now,
                entity_type=EntityType.WEATHER_FORECAST,
                agency_ids=(),
                route_ids=(),
                trip_ids=(),
                stop_ids=(),
                corridor_ids=(),
                geometry=None,
                severity=EventSeverity.MINOR,
                payload={
                    "precipitation_probability": prob,
                    "short_forecast": period.get("shortForecast"),
                    "temperature": period.get("temperature"),
                    "wind_speed": period.get("windSpeed"),
                    "start_time": period.get("startTime"),
                    "end_time": period.get("endTime"),
                },
                quality=EventQuality(True, False, 0, 0.9, ()),
            )
        ]


class NwsAlertsNormalizer:
    source = SourceKey.NWS_ALERTS

    def normalize(self, raw: RawSourceResult) -> list[CanonicalEvent]:
        data = json.loads(raw.payload.decode("utf-8"))
        features = data.get("features", [])
        now = utc_now()
        events: list[CanonicalEvent] = []
        for feature in features:
            props = feature.get("properties", {})
            event_name = str(props.get("event", "alert"))
            severity_raw = str(props.get("severity", "Unknown")).casefold()
            severity = {
                "extreme": EventSeverity.CRITICAL,
                "severe": EventSeverity.SEVERE,
                "moderate": EventSeverity.MODERATE,
                "minor": EventSeverity.MINOR,
            }.get(severity_raw, EventSeverity.UNKNOWN)
            entity_id = str(props.get("id") or feature.get("id") or event_name)
            events.append(
                CanonicalEvent(
                    event_id=deterministic_event_id(self.source.value, entity_id),
                    source=self.source,
                    source_entity_id=entity_id,
                    source_timestamp=raw.source_timestamp,
                    observed_at=now,
                    received_at=now,
                    entity_type=EntityType.WEATHER_ALERT,
                    agency_ids=(),
                    route_ids=(),
                    trip_ids=(),
                    stop_ids=(),
                    corridor_ids=(),
                    geometry=feature.get("geometry"),
                    severity=severity,
                    payload={
                        "event": event_name,
                        "severity": props.get("severity"),
                        "urgency": props.get("urgency"),
                        "certainty": props.get("certainty"),
                        "effective": props.get("effective"),
                        "expires": props.get("expires"),
                        "headline": props.get("headline"),
                    },
                    quality=EventQuality(True, False, 0, 0.85, ()),
                )
            )
        return events
