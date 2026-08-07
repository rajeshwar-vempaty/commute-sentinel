from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from uuid import UUID

from commute_sentinel.domain.enums import (
    DeliveryStatus,
    EntityType,
    EventSeverity,
    NotificationChannel,
    ReasonCode,
    RecommendedAction,
    RiskLevel,
    SourceKey,
    SourceStatus,
    TravelMode,
)


@dataclass(frozen=True, slots=True)
class EventQuality:
    schema_valid: bool
    is_stale: bool
    age_seconds: int
    confidence: float
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CanonicalEvent:
    event_id: str
    source: SourceKey
    source_entity_id: str
    source_timestamp: datetime | None
    observed_at: datetime
    received_at: datetime
    entity_type: EntityType
    agency_ids: tuple[str, ...]
    route_ids: tuple[str, ...]
    trip_ids: tuple[str, ...]
    stop_ids: tuple[str, ...]
    corridor_ids: tuple[str, ...]
    geometry: dict[str, object] | None
    severity: EventSeverity
    payload: dict[str, object]
    quality: EventQuality
    raw_payload_reference: str | None = None


@dataclass(slots=True)
class ProfileSchedule:
    days_of_week: tuple[int, ...]  # 0=Mon .. 6=Sun
    normal_departure_time: time


@dataclass(slots=True)
class CommuteProfile:
    profile_id: UUID
    user_id: UUID
    profile_name: str
    timezone: str
    origin_lat: float
    origin_lon: float
    destination_lat: float
    destination_lon: float
    required_arrival_time: time
    schedule: ProfileSchedule
    route_ids: tuple[str, ...]
    stop_ids: tuple[str, ...]
    agency_ids: tuple[str, ...]
    corridor_ids: tuple[str, ...]
    max_acceptable_lateness_minutes: int
    arrival_buffer_minutes: int
    minimum_transfer_slack_minutes: int
    maximum_walking_distance_meters: int
    maximum_transfers: int
    weather_sensitivity: float
    accessibility_requirements: tuple[str, ...]
    primary_travel_modes: tuple[TravelMode, ...]
    fallback_preference: str
    notification_channel: NotificationChannel
    notification_cooldown_minutes: int
    monitoring_window_minutes: int
    enabled: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class MatchedEvent:
    event: CanonicalEvent
    match_reasons: tuple[str, ...]
    relevance_score: float


@dataclass(frozen=True, slots=True)
class SourceObservationStatus:
    source: SourceKey
    status: SourceStatus
    feed_age_seconds: int | None
    message: str | None = None


@dataclass(frozen=True, slots=True)
class CommuteSnapshot:
    snapshot_id: UUID
    profile_id: UUID
    evaluation_time: datetime
    required_arrival_time: datetime
    planned_departure_time: datetime | None
    planned_arrival_time: datetime | None
    route_ids: tuple[str, ...]
    trip_ids: tuple[str, ...]
    max_relevant_delay_seconds: int
    cancelled_trip_ids: tuple[str, ...]
    service_alert_ids: tuple[str, ...]
    traffic_event_ids: tuple[str, ...]
    work_zone_ids: tuple[str, ...]
    weather_alert_ids: tuple[str, ...]
    precipitation_probability: float | None
    transfer_slack_minutes: int | None
    walking_distance_meters: int | None
    alternate_route_available: bool
    source_statuses: tuple[SourceObservationStatus, ...]
    confidence: float
    matched_events: tuple[MatchedEvent, ...]


@dataclass(frozen=True, slots=True)
class RouteLeg:
    mode: str
    route_id: str | None
    from_name: str
    to_name: str
    departure: datetime
    arrival: datetime
    distance_meters: int | None = None


@dataclass(frozen=True, slots=True)
class RouteAlternative:
    alternative_id: str
    departure: datetime
    arrival: datetime
    duration_seconds: int
    transfers: int
    walking_distance_meters: int
    route_ids: tuple[str, ...]
    legs: tuple[RouteLeg, ...]
    summary: str


@dataclass(frozen=True, slots=True)
class AssessmentEvidence:
    matched_event_ids: tuple[str, ...]
    max_delay_seconds: int
    cancelled: bool
    reason_details: tuple[str, ...]
    source_statuses: tuple[SourceObservationStatus, ...]
    fingerprint_inputs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CommuteAssessment:
    assessment_id: UUID
    profile_id: UUID
    snapshot_id: UUID
    risk_score: int
    risk_level: RiskLevel
    should_notify: bool
    predicted_departure: datetime | None
    predicted_arrival: datetime | None
    estimated_lateness_minutes: int
    confidence: float
    reason_codes: tuple[ReasonCode, ...]
    human_readable_reasons: tuple[str, ...]
    recommended_action: RecommendedAction
    alternatives: tuple[RouteAlternative, ...]
    evidence: AssessmentEvidence
    evidence_fingerprint: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class Explanation:
    text: str
    provider: str
    model: str | None
    validated: bool
    latency_ms: int | None = None


@dataclass(frozen=True, slots=True)
class Notification:
    notification_id: UUID
    assessment_id: UUID
    profile_id: UUID
    channel: NotificationChannel
    title: str
    body: str
    fingerprint: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class DeliveryResult:
    status: DeliveryStatus
    detail: str
    attempt: int = 1


@dataclass(frozen=True, slots=True)
class SourceHealth:
    source: SourceKey
    status: SourceStatus
    last_success_at: datetime | None
    feed_age_seconds: int | None
    error_category: str | None
    message: str | None


@dataclass(frozen=True, slots=True)
class RiskRuleConfig:
    cancellation_min_score: int = 95
    delay_exceeds_buffer_max_points: int = 40
    transfer_slack_below_minutes: int = 5
    transfer_slack_points: int = 25
    service_alert_points: int = 20
    traffic_incident_points: int = 15
    work_zone_points_min: int = 10
    work_zone_points_max: int = 15
    weather_alert_points_min: int = 10
    weather_alert_points_max: int = 15
    high_precip_points_min: int = 5
    high_precip_points_max: int = 10
    high_precip_threshold: float = 0.5
    notify_score_threshold: int = 50
    normal_max: int = 24
    elevated_max: int = 49
    high_max: int = 79


@dataclass(frozen=True, slots=True)
class FreshnessPolicy:
    preferred_age_seconds: int
    warning_age_seconds: int
    stale_age_seconds: int


DEFAULT_FRESHNESS: dict[SourceKey, FreshnessPolicy] = {
    SourceKey.SF511_TRIP_UPDATES: FreshnessPolicy(90, 180, 300),
    SourceKey.SF511_SERVICE_ALERTS: FreshnessPolicy(300, 900, 1800),
    SourceKey.SF511_VEHICLE_POSITIONS: FreshnessPolicy(90, 180, 300),
    SourceKey.SF511_TRAFFIC: FreshnessPolicy(300, 900, 1800),
    SourceKey.SF511_WZDX: FreshnessPolicy(600, 1800, 3600),
    SourceKey.NWS_FORECAST: FreshnessPolicy(1800, 3600, 7200),
    SourceKey.NWS_ALERTS: FreshnessPolicy(300, 900, 1800),
    SourceKey.OTP: FreshnessPolicy(60, 120, 300),
    SourceKey.SYNTHETIC: FreshnessPolicy(60, 120, 300),
}


@dataclass(frozen=True, slots=True)
class User:
    user_id: UUID
    display_name: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class CalendarDayContext:
    local_date: date
    timezone: str
