from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import JSON


class Base(DeclarativeBase):
    pass


# Prefer JSONB on Postgres; fall back to JSON for SQLite tests
JsonType = JSON().with_variant(JSONB(), "postgresql")
UuidType = UUID(as_uuid=True)


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[Any] = mapped_column(UuidType, primary_key=True, default=uuid4)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CommuteProfileRow(Base):
    __tablename__ = "commute_profiles"
    __table_args__ = (UniqueConstraint("user_id", "profile_name", name="uq_user_profile_name"),)

    id: Mapped[Any] = mapped_column(UuidType, primary_key=True, default=uuid4)
    user_id: Mapped[Any] = mapped_column(
        UuidType, ForeignKey("users.id"), nullable=False, index=True
    )
    profile_name: Mapped[str] = mapped_column(String(120), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    origin_lat: Mapped[float] = mapped_column(Float, nullable=False)
    origin_lon: Mapped[float] = mapped_column(Float, nullable=False)
    destination_lat: Mapped[float] = mapped_column(Float, nullable=False)
    destination_lon: Mapped[float] = mapped_column(Float, nullable=False)
    required_arrival_time: Mapped[str] = mapped_column(String(16), nullable=False)
    normal_departure_time: Mapped[str] = mapped_column(String(16), nullable=False)
    days_of_week: Mapped[list[Any]] = mapped_column(JsonType, nullable=False)
    route_ids: Mapped[list[Any]] = mapped_column(JsonType, nullable=False, default=list)
    stop_ids: Mapped[list[Any]] = mapped_column(JsonType, nullable=False, default=list)
    agency_ids: Mapped[list[Any]] = mapped_column(JsonType, nullable=False, default=list)
    corridor_ids: Mapped[list[Any]] = mapped_column(JsonType, nullable=False, default=list)
    max_acceptable_lateness_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    arrival_buffer_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    minimum_transfer_slack_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    maximum_walking_distance_meters: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1200
    )
    maximum_transfers: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    weather_sensitivity: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    accessibility_requirements: Mapped[list[Any]] = mapped_column(
        JsonType, nullable=False, default=list
    )
    primary_travel_modes: Mapped[list[Any]] = mapped_column(JsonType, nullable=False, default=list)
    fallback_preference: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notification_channel: Mapped[str] = mapped_column(String(32), nullable=False, default="console")
    notification_cooldown_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    monitoring_window_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IngestionRunRow(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[Any] = mapped_column(UuidType, primary_key=True, default=uuid4)
    source: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    events_received: Mapped[int] = mapped_column(Integer, default=0)
    events_normalized: Mapped[int] = mapped_column(Integer, default=0)
    events_rejected: Mapped[int] = mapped_column(Integer, default=0)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class RawSourcePayloadRow(Base):
    __tablename__ = "raw_source_payloads"

    id: Mapped[Any] = mapped_column(UuidType, primary_key=True, default=uuid4)
    ingestion_run_id: Mapped[Any] = mapped_column(
        UuidType, ForeignKey("ingestion_runs.id"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    payload: Mapped[bytes] = mapped_column(nullable=False)
    retention_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CanonicalEventRow(Base):
    __tablename__ = "canonical_events"

    event_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_entity_id: Mapped[str] = mapped_column(String(200), nullable=False)
    source_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    agency_ids: Mapped[list[Any]] = mapped_column(JsonType, nullable=False, default=list)
    route_ids: Mapped[list[Any]] = mapped_column(JsonType, nullable=False, default=list)
    trip_ids: Mapped[list[Any]] = mapped_column(JsonType, nullable=False, default=list)
    stop_ids: Mapped[list[Any]] = mapped_column(JsonType, nullable=False, default=list)
    corridor_ids: Mapped[list[Any]] = mapped_column(JsonType, nullable=False, default=list)
    geometry: Mapped[dict[str, Any] | None] = mapped_column(JsonType, nullable=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False)
    quality: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False)
    raw_payload_reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CommuteSnapshotRow(Base):
    __tablename__ = "commute_snapshots"

    id: Mapped[Any] = mapped_column(UuidType, primary_key=True, default=uuid4)
    profile_id: Mapped[Any] = mapped_column(UuidType, ForeignKey("commute_profiles.id"), index=True)
    evaluation_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CommuteAssessmentRow(Base):
    __tablename__ = "commute_assessments"

    id: Mapped[Any] = mapped_column(UuidType, primary_key=True, default=uuid4)
    profile_id: Mapped[Any] = mapped_column(UuidType, ForeignKey("commute_profiles.id"), index=True)
    snapshot_id: Mapped[Any] = mapped_column(UuidType, ForeignKey("commute_snapshots.id"))
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    should_notify: Mapped[bool] = mapped_column(Boolean, nullable=False)
    predicted_departure: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    predicted_arrival: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    estimated_lateness_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    reason_codes: Mapped[list[Any]] = mapped_column(JsonType, nullable=False)
    human_readable_reasons: Mapped[list[Any]] = mapped_column(JsonType, nullable=False)
    recommended_action: Mapped[str] = mapped_column(String(64), nullable=False)
    alternatives: Mapped[list[Any]] = mapped_column(JsonType, nullable=False, default=list)
    evidence: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False)
    evidence_fingerprint: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NotificationRow(Base):
    __tablename__ = "notifications"

    id: Mapped[Any] = mapped_column(UuidType, primary_key=True, default=uuid4)
    assessment_id: Mapped[Any] = mapped_column(
        UuidType, ForeignKey("commute_assessments.id"), index=True
    )
    profile_id: Mapped[Any] = mapped_column(UuidType, ForeignKey("commute_profiles.id"), index=True)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NotificationDeliveryRow(Base):
    __tablename__ = "notification_deliveries"

    id: Mapped[Any] = mapped_column(UuidType, primary_key=True, default=uuid4)
    notification_id: Mapped[Any] = mapped_column(
        UuidType, ForeignKey("notifications.id"), index=True
    )
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SourceHealthRow(Base):
    __tablename__ = "source_health"

    source: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    feed_age_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DeadLetterRow(Base):
    __tablename__ = "dead_letters"

    id: Mapped[Any] = mapped_column(UuidType, primary_key=True, default=uuid4)
    source: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    payload_ref: Mapped[str | None] = mapped_column(String(200), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JsonType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserFeedbackRow(Base):
    __tablename__ = "user_feedback"

    id: Mapped[Any] = mapped_column(UuidType, primary_key=True, default=uuid4)
    notification_id: Mapped[Any] = mapped_column(
        UuidType, ForeignKey("notifications.id"), index=True
    )
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
