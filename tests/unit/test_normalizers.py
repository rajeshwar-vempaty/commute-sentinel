from __future__ import annotations

import json
from datetime import timedelta
from uuid import uuid4

import pytest

from commute_sentinel.application.ports import FetchContext, RawSourceResult
from commute_sentinel.domain.enums import ReasonCode, RecommendedAction, RiskLevel, SourceKey
from commute_sentinel.domain.ids import utc_now
from commute_sentinel.domain.models import AssessmentEvidence, CommuteAssessment, RouteAlternative
from commute_sentinel.infrastructure.llm.providers import validate_explanation
from commute_sentinel.infrastructure.sources.nws.client import (
    NwsAlertsNormalizer,
    NwsForecastNormalizer,
)
from commute_sentinel.infrastructure.sources.sf511.traffic import (
    Sf511TrafficNormalizer,
    Sf511WzdxNormalizer,
    normalize_road_name,
)
from commute_sentinel.infrastructure.sources.synthetic import (
    SyntheticDelayAdapter,
    SyntheticDelayNormalizer,
)


@pytest.mark.asyncio
async def test_synthetic_normalizer_delay() -> None:
    adapter = SyntheticDelayAdapter(delay_seconds=720)
    normalizer = SyntheticDelayNormalizer()
    raw = await adapter.fetch(FetchContext(correlation_id="c", requested_at=utc_now()))
    events = normalizer.normalize(raw)
    assert len(events) == 1
    assert events[0].payload["delay_seconds"] == 720


def test_traffic_normalizer_and_road_names() -> None:
    assert "us 101" in normalize_road_name("US-101 Northbound")
    payload = {
        "events": [
            {
                "id": "511.org/1",
                "status": "ACTIVE",
                "headline": "Accident",
                "event_type": "INCIDENT",
                "severity": "MAJOR",
                "roads": [{"name": "US-101 N", "direction": "Northbound"}],
                "geography": {"type": "Point", "coordinates": [-122.4, 37.7]},
            }
        ]
    }
    raw = RawSourceResult(
        source=SourceKey.SF511_TRAFFIC,
        fetched_at=utc_now(),
        content_type="application/json",
        payload=json.dumps(payload).encode(),
        http_status=200,
        headers={},
        source_timestamp=utc_now(),
    )
    events = Sf511TrafficNormalizer().normalize(raw)
    assert len(events) == 1
    assert events[0].corridor_ids


def test_wzdx_normalizer() -> None:
    payload = {
        "features": [
            {
                "id": "wz-1",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[-122.4, 37.7], [-122.41, 37.71]],
                },
                "properties": {
                    "core_details": {
                        "road_names": ["I-280"],
                        "description": "Lane closure",
                        "event_status": "active",
                    }
                },
            }
        ]
    }
    raw = RawSourceResult(
        source=SourceKey.SF511_WZDX,
        fetched_at=utc_now(),
        content_type="application/geo+json",
        payload=json.dumps(payload).encode(),
        http_status=200,
        headers={},
        source_timestamp=utc_now(),
    )
    events = Sf511WzdxNormalizer().normalize(raw)
    assert len(events) == 1


def test_nws_forecast_and_alerts() -> None:
    forecast = {
        "properties": {
            "periods": [
                {
                    "startTime": "2026-08-06T08:00:00-07:00",
                    "endTime": "2026-08-06T09:00:00-07:00",
                    "shortForecast": "Light rain",
                    "probabilityOfPrecipitation": {"value": 70},
                    "temperature": 58,
                    "windSpeed": "10 mph",
                }
            ]
        }
    }
    raw = RawSourceResult(
        source=SourceKey.NWS_FORECAST,
        fetched_at=utc_now(),
        content_type="application/json",
        payload=json.dumps(forecast).encode(),
        http_status=200,
        headers={},
        source_timestamp=utc_now(),
    )
    events = NwsForecastNormalizer().normalize(raw)
    assert events[0].payload["precipitation_probability"] == 0.7

    alerts = {
        "features": [
            {
                "id": "alert-1",
                "geometry": None,
                "properties": {
                    "id": "alert-1",
                    "event": "Wind Advisory",
                    "severity": "Moderate",
                    "urgency": "Expected",
                    "certainty": "Likely",
                    "effective": "2026-08-06T00:00:00Z",
                    "expires": "2026-08-07T00:00:00Z",
                    "headline": "Wind Advisory",
                },
            }
        ]
    }
    raw2 = RawSourceResult(
        source=SourceKey.NWS_ALERTS,
        fetched_at=utc_now(),
        content_type="application/geo+json",
        payload=json.dumps(alerts).encode(),
        http_status=200,
        headers={},
        source_timestamp=utc_now(),
    )
    assert NwsAlertsNormalizer().normalize(raw2)


def test_llm_validation_rejects_invented_route() -> None:
    now = utc_now()
    assessment = CommuteAssessment(
        assessment_id=uuid4(),
        profile_id=uuid4(),
        snapshot_id=uuid4(),
        risk_score=50,
        risk_level=RiskLevel.HIGH,
        should_notify=True,
        predicted_departure=now,
        predicted_arrival=now + timedelta(minutes=40),
        estimated_lateness_minutes=10,
        confidence=0.9,
        reason_codes=(ReasonCode.DELAY_EXCEEDS_BUFFER,),
        human_readable_reasons=("delay",),
        recommended_action=RecommendedAction.LEAVE_EARLIER,
        alternatives=(
            RouteAlternative(
                alternative_id="a1",
                departure=now,
                arrival=now + timedelta(minutes=30),
                duration_seconds=1800,
                transfers=0,
                walking_distance_meters=200,
                route_ids=("BA:Yellow",),
                legs=(),
                summary="yellow",
            ),
        ),
        evidence=AssessmentEvidence(
            matched_event_ids=(),
            max_delay_seconds=720,
            cancelled=False,
            reason_details=(),
            source_statuses=(),
            fingerprint_inputs=(),
        ),
        evidence_fingerprint="x",
        created_at=now,
    )
    assert validate_explanation("Take BA:Yellow instead", assessment) is True
    assert validate_explanation("Take ZZ:FakeRoute instead", assessment) is False
