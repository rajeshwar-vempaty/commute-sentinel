"""Baseline schema for Commute Sentinel.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-08-06
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None

JsonType = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
UuidType = sa.Uuid()


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", UuidType, primary_key=True),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "commute_profiles",
        sa.Column("id", UuidType, primary_key=True),
        sa.Column("user_id", UuidType, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("profile_name", sa.String(120), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("origin_lat", sa.Float(), nullable=False),
        sa.Column("origin_lon", sa.Float(), nullable=False),
        sa.Column("destination_lat", sa.Float(), nullable=False),
        sa.Column("destination_lon", sa.Float(), nullable=False),
        sa.Column("required_arrival_time", sa.String(16), nullable=False),
        sa.Column("normal_departure_time", sa.String(16), nullable=False),
        sa.Column("days_of_week", JsonType, nullable=False),
        sa.Column("route_ids", JsonType, nullable=False),
        sa.Column("stop_ids", JsonType, nullable=False),
        sa.Column("agency_ids", JsonType, nullable=False),
        sa.Column("corridor_ids", JsonType, nullable=False),
        sa.Column("max_acceptable_lateness_minutes", sa.Integer(), nullable=False),
        sa.Column("arrival_buffer_minutes", sa.Integer(), nullable=False),
        sa.Column("minimum_transfer_slack_minutes", sa.Integer(), nullable=False),
        sa.Column("maximum_walking_distance_meters", sa.Integer(), nullable=False),
        sa.Column("maximum_transfers", sa.Integer(), nullable=False),
        sa.Column("weather_sensitivity", sa.Float(), nullable=False),
        sa.Column("accessibility_requirements", JsonType, nullable=False),
        sa.Column("primary_travel_modes", JsonType, nullable=False),
        sa.Column("fallback_preference", sa.Text(), nullable=False),
        sa.Column("notification_channel", sa.String(32), nullable=False),
        sa.Column("notification_cooldown_minutes", sa.Integer(), nullable=False),
        sa.Column("monitoring_window_minutes", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "profile_name", name="uq_user_profile_name"),
    )
    op.create_index("ix_commute_profiles_user_id", "commute_profiles", ["user_id"])

    op.create_table(
        "ingestion_runs",
        sa.Column("id", UuidType, primary_key=True),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("events_received", sa.Integer()),
        sa.Column("events_normalized", sa.Integer()),
        sa.Column("events_rejected", sa.Integer()),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
    )
    op.create_table(
        "raw_source_payloads",
        sa.Column("id", UuidType, primary_key=True),
        sa.Column("ingestion_run_id", UuidType, sa.ForeignKey("ingestion_runs.id"), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("content_type", sa.String(128), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "canonical_events",
        sa.Column("event_id", sa.String(80), primary_key=True),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("source_entity_id", sa.String(200), nullable=False),
        sa.Column("source_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("agency_ids", JsonType, nullable=False),
        sa.Column("route_ids", JsonType, nullable=False),
        sa.Column("trip_ids", JsonType, nullable=False),
        sa.Column("stop_ids", JsonType, nullable=False),
        sa.Column("corridor_ids", JsonType, nullable=False),
        sa.Column("geometry", JsonType, nullable=True),
        sa.Column("severity", sa.String(32), nullable=False),
        sa.Column("payload", JsonType, nullable=False),
        sa.Column("quality", JsonType, nullable=False),
        sa.Column("raw_payload_reference", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "commute_snapshots",
        sa.Column("id", UuidType, primary_key=True),
        sa.Column("profile_id", UuidType, sa.ForeignKey("commute_profiles.id")),
        sa.Column("evaluation_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("snapshot", JsonType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "commute_assessments",
        sa.Column("id", UuidType, primary_key=True),
        sa.Column("profile_id", UuidType, sa.ForeignKey("commute_profiles.id")),
        sa.Column("snapshot_id", UuidType, sa.ForeignKey("commute_snapshots.id")),
        sa.Column("risk_score", sa.Integer(), nullable=False),
        sa.Column("risk_level", sa.String(32), nullable=False),
        sa.Column("should_notify", sa.Boolean(), nullable=False),
        sa.Column("predicted_departure", sa.DateTime(timezone=True), nullable=True),
        sa.Column("predicted_arrival", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estimated_lateness_minutes", sa.Integer(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("reason_codes", JsonType, nullable=False),
        sa.Column("human_readable_reasons", JsonType, nullable=False),
        sa.Column("recommended_action", sa.String(64), nullable=False),
        sa.Column("alternatives", JsonType, nullable=False),
        sa.Column("evidence", JsonType, nullable=False),
        sa.Column("evidence_fingerprint", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "notifications",
        sa.Column("id", UuidType, primary_key=True),
        sa.Column("assessment_id", UuidType, sa.ForeignKey("commute_assessments.id")),
        sa.Column("profile_id", UuidType, sa.ForeignKey("commute_profiles.id")),
        sa.Column("channel", sa.String(32), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "notification_deliveries",
        sa.Column("id", UuidType, primary_key=True),
        sa.Column("notification_id", UuidType, sa.ForeignKey("notifications.id")),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "source_health",
        sa.Column("source", sa.String(64), primary_key=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("feed_age_seconds", sa.Integer(), nullable=True),
        sa.Column("error_category", sa.String(64), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "dead_letters",
        sa.Column("id", UuidType, primary_key=True),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("reason", sa.String(200), nullable=False),
        sa.Column("payload_ref", sa.String(200), nullable=True),
        sa.Column("details", JsonType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "user_feedback",
        sa.Column("id", UuidType, primary_key=True),
        sa.Column("notification_id", UuidType, sa.ForeignKey("notifications.id")),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    for table in [
        "user_feedback",
        "dead_letters",
        "source_health",
        "notification_deliveries",
        "notifications",
        "commute_assessments",
        "commute_snapshots",
        "canonical_events",
        "raw_source_payloads",
        "ingestion_runs",
        "commute_profiles",
        "users",
    ]:
        op.drop_table(table)
