from __future__ import annotations

from datetime import time
from uuid import uuid4

from commute_sentinel.application.services.matching import ExactRouteMatcher
from commute_sentinel.application.services.risk_engine import (
    DeterministicRiskEngine,
    SnapshotBuilder,
)
from commute_sentinel.domain.enums import (
    EntityType,
    EventSeverity,
    NotificationChannel,
    ReasonCode,
    TravelMode,
)
from commute_sentinel.domain.ids import deterministic_event_id, evidence_fingerprint, utc_now
from commute_sentinel.domain.models import (
    CanonicalEvent,
    CommuteProfile,
    EventQuality,
    MatchedEvent,
    ProfileSchedule,
)
from commute_sentinel.domain.rules.risk import recommend_action, score_to_level


def _profile(**kwargs) -> CommuteProfile:
    now = utc_now()
    base = dict(
        profile_id=uuid4(),
        user_id=uuid4(),
        profile_name="test",
        timezone="America/Los_Angeles",
        origin_lat=37.79,
        origin_lon=-122.40,
        destination_lat=37.60,
        destination_lon=-122.39,
        required_arrival_time=time(9, 0),
        schedule=ProfileSchedule(days_of_week=(0, 1, 2, 3, 4), normal_departure_time=time(8, 5)),
        route_ids=("BA:Yellow",),
        stop_ids=("BA:EMBR",),
        agency_ids=("BA",),
        corridor_ids=("US-101",),
        max_acceptable_lateness_minutes=5,
        arrival_buffer_minutes=10,
        minimum_transfer_slack_minutes=5,
        maximum_walking_distance_meters=1200,
        maximum_transfers=2,
        weather_sensitivity=0.5,
        accessibility_requirements=(),
        primary_travel_modes=(TravelMode.TRANSIT,),
        fallback_preference="use Caltrain",
        notification_channel=NotificationChannel.CONSOLE,
        notification_cooldown_minutes=30,
        monitoring_window_minutes=90,
        enabled=True,
        created_at=now,
        updated_at=now,
    )
    base.update(kwargs)
    return CommuteProfile(**base)


def _event(
    *,
    delay: int = 0,
    cancelled: bool = False,
    route: str = "BA:Yellow",
    stop: str = "BA:EMBR",
) -> CanonicalEvent:
    now = utc_now()
    entity = EntityType.TRIP_CANCELLATION if cancelled else EntityType.TRIP_UPDATE
    return CanonicalEvent(
        event_id=deterministic_event_id("t", str(delay), str(cancelled), route, stop),
        source=__import__(
            "commute_sentinel.domain.enums", fromlist=["SourceKey"]
        ).SourceKey.SYNTHETIC,
        source_entity_id="trip1",
        source_timestamp=now,
        observed_at=now,
        received_at=now,
        entity_type=entity,
        agency_ids=("BA",) if route.startswith("BA:") else ("OTHER",),
        route_ids=(route,),
        trip_ids=("TRIP1",),
        stop_ids=(stop,),
        corridor_ids=(),
        geometry=None,
        severity=EventSeverity.MAJOR,
        payload={"delay_seconds": delay, "cancelled": cancelled},
        quality=EventQuality(True, False, 0, 1.0, ()),
    )


def test_domain_has_no_infra_imports() -> None:
    import commute_sentinel.domain as domain

    # Domain package must remain importable without FastAPI/SQLAlchemy/etc. in its own namespace.
    assert domain.__name__ == "commute_sentinel.domain"
    assert "fastapi" not in domain.__dict__
    assert "sqlalchemy" not in domain.__dict__


def test_score_thresholds() -> None:
    assert score_to_level(0).value == "NORMAL"
    assert score_to_level(25).value == "ELEVATED"
    assert score_to_level(50).value == "HIGH"
    assert score_to_level(80).value == "CRITICAL"


def test_matcher_relevant_and_irrelevant() -> None:
    profile = _profile()
    matcher = ExactRouteMatcher()
    relevant = _event(delay=120)
    irrelevant = _event(delay=120, route="OTHER:Line", stop="OTHER:STOP")
    matched = matcher.match(profile, [relevant, irrelevant])
    ids = {m.event.event_id for m in matched}
    assert relevant.event_id in ids
    assert irrelevant.event_id not in ids


def test_delay_within_buffer_not_high() -> None:
    profile = _profile(arrival_buffer_minutes=10)
    matched = [MatchedEvent(_event(delay=5 * 60), ("route",), 1.0)]
    snapshot = SnapshotBuilder().build(profile, matched)
    assessment = DeterministicRiskEngine().assess(profile, matched, None, snapshot=snapshot)
    assert assessment.risk_level.value in {"NORMAL", "ELEVATED"}
    assert assessment.should_notify is False


def test_delay_exceeds_buffer_high() -> None:
    profile = _profile(arrival_buffer_minutes=10)
    matched = [MatchedEvent(_event(delay=12 * 60), ("route",), 1.0)]
    snapshot = SnapshotBuilder().build(profile, matched)
    assessment = DeterministicRiskEngine().assess(profile, matched, None, snapshot=snapshot)
    assert assessment.risk_score >= 50
    assert assessment.risk_level.value in {"HIGH", "CRITICAL"}
    assert ReasonCode.DELAY_EXCEEDS_BUFFER in assessment.reason_codes
    assert assessment.should_notify is True


def test_cancellation_critical() -> None:
    profile = _profile()
    matched = [MatchedEvent(_event(cancelled=True), ("route",), 1.0)]
    snapshot = SnapshotBuilder().build(profile, matched)
    assessment = DeterministicRiskEngine().assess(profile, matched, None, snapshot=snapshot)
    assert assessment.risk_score >= 95
    assert assessment.risk_level.value == "CRITICAL"
    assert ReasonCode.TRIP_CANCELLED in assessment.reason_codes


def test_duplicate_fingerprint_suppresses_notify() -> None:
    profile = _profile()
    matched = [MatchedEvent(_event(delay=12 * 60), ("route",), 1.0)]
    snapshot = SnapshotBuilder().build(profile, matched)
    engine = DeterministicRiskEngine()
    first = engine.assess(profile, matched, None, snapshot=snapshot)
    second = engine.assess(profile, matched, None, snapshot=snapshot, previous=first)
    assert first.should_notify is True
    assert second.should_notify is False


def test_evidence_fingerprint_stable() -> None:
    a = evidence_fingerprint(("b", "a"))
    b = evidence_fingerprint(("a", "b"))
    assert a == b


def test_recommend_action() -> None:
    assert (
        recommend_action(
            (ReasonCode.TRIP_CANCELLED,), estimated_lateness_minutes=0, has_alternatives=True
        ).value
        == "use_fallback"
    )
    assert (
        recommend_action(
            (ReasonCode.DELAY_EXCEEDS_BUFFER,),
            estimated_lateness_minutes=10,
            has_alternatives=False,
        ).value
        == "leave_earlier"
    )
