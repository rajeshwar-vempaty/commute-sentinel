from __future__ import annotations

from datetime import time
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator

from commute_sentinel.domain.enums import (
    NotificationChannel,
    ReasonCode,
    RecommendedAction,
    RiskLevel,
    SourceStatus,
    TravelMode,
)
from commute_sentinel.domain.ids import utc_now
from commute_sentinel.domain.models import CommuteProfile, ProfileSchedule, User


class ErrorEnvelope(BaseModel):
    error_code: str
    message: str
    correlation_id: str
    validation_details: dict[str, object] | None = None
    retryable: bool = False


class ProfileCreateRequest(BaseModel):
    profile_name: str = Field(min_length=1, max_length=120)
    timezone: str = "America/Los_Angeles"
    origin_lat: float
    origin_lon: float
    destination_lat: float
    destination_lon: float
    required_arrival_time: time
    normal_departure_time: time
    days_of_week: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    route_ids: list[str] = Field(default_factory=list)
    stop_ids: list[str] = Field(default_factory=list)
    agency_ids: list[str] = Field(default_factory=list)
    corridor_ids: list[str] = Field(default_factory=list)
    max_acceptable_lateness_minutes: int = 5
    arrival_buffer_minutes: int = 10
    minimum_transfer_slack_minutes: int = 5
    maximum_walking_distance_meters: int = 1200
    maximum_transfers: int = 2
    weather_sensitivity: float = 0.5
    accessibility_requirements: list[str] = Field(default_factory=list)
    primary_travel_modes: list[TravelMode] = Field(
        default_factory=lambda: [TravelMode.TRANSIT, TravelMode.WALK]
    )
    fallback_preference: str = "take next available train or bus"
    notification_channel: NotificationChannel = NotificationChannel.CONSOLE
    notification_cooldown_minutes: int = 30
    monitoring_window_minutes: int = 90
    enabled: bool = True
    user_id: UUID | None = None

    @field_validator("days_of_week")
    @classmethod
    def validate_days(cls, value: list[int]) -> list[int]:
        if not value:
            raise ValueError("days_of_week must not be empty")
        if any(day < 0 or day > 6 for day in value):
            raise ValueError("days_of_week values must be 0..6")
        return sorted(set(value))

    @field_validator("origin_lat", "destination_lat")
    @classmethod
    def validate_lat(cls, value: float) -> float:
        if value < -90 or value > 90:
            raise ValueError("latitude out of range")
        return value

    @field_validator("origin_lon", "destination_lon")
    @classmethod
    def validate_lon(cls, value: float) -> float:
        if value < -180 or value > 180:
            raise ValueError("longitude out of range")
        return value


class ProfileUpdateRequest(BaseModel):
    profile_name: str | None = None
    timezone: str | None = None
    origin_lat: float | None = None
    origin_lon: float | None = None
    destination_lat: float | None = None
    destination_lon: float | None = None
    required_arrival_time: time | None = None
    normal_departure_time: time | None = None
    days_of_week: list[int] | None = None
    route_ids: list[str] | None = None
    stop_ids: list[str] | None = None
    agency_ids: list[str] | None = None
    corridor_ids: list[str] | None = None
    max_acceptable_lateness_minutes: int | None = None
    arrival_buffer_minutes: int | None = None
    minimum_transfer_slack_minutes: int | None = None
    maximum_walking_distance_meters: int | None = None
    maximum_transfers: int | None = None
    weather_sensitivity: float | None = None
    accessibility_requirements: list[str] | None = None
    primary_travel_modes: list[TravelMode] | None = None
    fallback_preference: str | None = None
    notification_channel: NotificationChannel | None = None
    notification_cooldown_minutes: int | None = None
    monitoring_window_minutes: int | None = None
    enabled: bool | None = None


class ProfileResponse(BaseModel):
    profile_id: UUID
    user_id: UUID
    profile_name: str
    timezone: str
    origin_lat: float
    origin_lon: float
    destination_lat: float
    destination_lon: float
    required_arrival_time: time
    normal_departure_time: time
    days_of_week: list[int]
    route_ids: list[str]
    stop_ids: list[str]
    agency_ids: list[str]
    corridor_ids: list[str]
    max_acceptable_lateness_minutes: int
    arrival_buffer_minutes: int
    minimum_transfer_slack_minutes: int
    maximum_walking_distance_meters: int
    maximum_transfers: int
    weather_sensitivity: float
    accessibility_requirements: list[str]
    primary_travel_modes: list[TravelMode]
    fallback_preference: str
    notification_channel: NotificationChannel
    notification_cooldown_minutes: int
    monitoring_window_minutes: int
    enabled: bool

    @classmethod
    def from_domain(cls, profile: CommuteProfile) -> ProfileResponse:
        return cls(
            profile_id=profile.profile_id,
            user_id=profile.user_id,
            profile_name=profile.profile_name,
            timezone=profile.timezone,
            origin_lat=profile.origin_lat,
            origin_lon=profile.origin_lon,
            destination_lat=profile.destination_lat,
            destination_lon=profile.destination_lon,
            required_arrival_time=profile.required_arrival_time,
            normal_departure_time=profile.schedule.normal_departure_time,
            days_of_week=list(profile.schedule.days_of_week),
            route_ids=list(profile.route_ids),
            stop_ids=list(profile.stop_ids),
            agency_ids=list(profile.agency_ids),
            corridor_ids=list(profile.corridor_ids),
            max_acceptable_lateness_minutes=profile.max_acceptable_lateness_minutes,
            arrival_buffer_minutes=profile.arrival_buffer_minutes,
            minimum_transfer_slack_minutes=profile.minimum_transfer_slack_minutes,
            maximum_walking_distance_meters=profile.maximum_walking_distance_meters,
            maximum_transfers=profile.maximum_transfers,
            weather_sensitivity=profile.weather_sensitivity,
            accessibility_requirements=list(profile.accessibility_requirements),
            primary_travel_modes=list(profile.primary_travel_modes),
            fallback_preference=profile.fallback_preference,
            notification_channel=profile.notification_channel,
            notification_cooldown_minutes=profile.notification_cooldown_minutes,
            monitoring_window_minutes=profile.monitoring_window_minutes,
            enabled=profile.enabled,
        )


class SourceHealthResponse(BaseModel):
    source: str
    status: SourceStatus
    last_success_at: str | None
    feed_age_seconds: int | None
    error_category: str | None
    message: str | None


class RouteAlternativeResponse(BaseModel):
    alternative_id: str
    departure: str
    arrival: str
    duration_seconds: int
    transfers: int
    walking_distance_meters: int
    route_ids: list[str]
    summary: str


class AssessmentResponse(BaseModel):
    assessment_id: UUID
    profile_id: UUID
    snapshot_id: UUID
    risk_score: int
    risk_level: RiskLevel
    should_notify: bool
    predicted_departure: str | None
    predicted_arrival: str | None
    estimated_lateness_minutes: int
    confidence: float
    reason_codes: list[ReasonCode]
    human_readable_reasons: list[str]
    recommended_action: RecommendedAction
    alternatives: list[RouteAlternativeResponse]
    evidence_fingerprint: str
    created_at: str


class NotificationResponse(BaseModel):
    notification_id: UUID
    assessment_id: UUID
    channel: NotificationChannel
    title: str
    body: str
    created_at: str


def profile_from_create(
    request: ProfileCreateRequest, *, user: User | None = None
) -> CommuteProfile:
    now = utc_now()
    user_id = request.user_id or (user.user_id if user else uuid4())
    return CommuteProfile(
        profile_id=uuid4(),
        user_id=user_id,
        profile_name=request.profile_name,
        timezone=request.timezone,
        origin_lat=request.origin_lat,
        origin_lon=request.origin_lon,
        destination_lat=request.destination_lat,
        destination_lon=request.destination_lon,
        required_arrival_time=request.required_arrival_time,
        schedule=ProfileSchedule(
            days_of_week=tuple(request.days_of_week),
            normal_departure_time=request.normal_departure_time,
        ),
        route_ids=tuple(request.route_ids),
        stop_ids=tuple(request.stop_ids),
        agency_ids=tuple(request.agency_ids),
        corridor_ids=tuple(request.corridor_ids),
        max_acceptable_lateness_minutes=request.max_acceptable_lateness_minutes,
        arrival_buffer_minutes=request.arrival_buffer_minutes,
        minimum_transfer_slack_minutes=request.minimum_transfer_slack_minutes,
        maximum_walking_distance_meters=request.maximum_walking_distance_meters,
        maximum_transfers=request.maximum_transfers,
        weather_sensitivity=request.weather_sensitivity,
        accessibility_requirements=tuple(request.accessibility_requirements),
        primary_travel_modes=tuple(request.primary_travel_modes),
        fallback_preference=request.fallback_preference,
        notification_channel=request.notification_channel,
        notification_cooldown_minutes=request.notification_cooldown_minutes,
        monitoring_window_minutes=request.monitoring_window_minutes,
        enabled=request.enabled,
        created_at=now,
        updated_at=now,
    )
