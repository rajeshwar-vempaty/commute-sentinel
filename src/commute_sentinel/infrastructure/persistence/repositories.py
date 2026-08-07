from __future__ import annotations

from datetime import datetime, time
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from commute_sentinel.domain.enums import (
    NotificationChannel,
    ReasonCode,
    RecommendedAction,
    RiskLevel,
    SourceKey,
    SourceStatus,
    TravelMode,
)
from commute_sentinel.domain.models import (
    AssessmentEvidence,
    CanonicalEvent,
    CommuteAssessment,
    CommuteProfile,
    CommuteSnapshot,
    EventQuality,
    Notification,
    ProfileSchedule,
    RouteAlternative,
    SourceHealth,
)
from commute_sentinel.infrastructure.persistence.models import (
    CanonicalEventRow,
    CommuteAssessmentRow,
    CommuteProfileRow,
    CommuteSnapshotRow,
    DeadLetterRow,
    NotificationRow,
    SourceHealthRow,
    UserRow,
)


def _time_to_str(value: time) -> str:
    return value.strftime("%H:%M:%S")


def _str_to_time(value: str) -> time:
    parts = [int(p) for p in value.split(":")]
    return time(parts[0], parts[1], parts[2] if len(parts) > 2 else 0)


def profile_to_row(profile: CommuteProfile) -> CommuteProfileRow:
    return CommuteProfileRow(
        id=profile.profile_id,
        user_id=profile.user_id,
        profile_name=profile.profile_name,
        timezone=profile.timezone,
        origin_lat=profile.origin_lat,
        origin_lon=profile.origin_lon,
        destination_lat=profile.destination_lat,
        destination_lon=profile.destination_lon,
        required_arrival_time=_time_to_str(profile.required_arrival_time),
        normal_departure_time=_time_to_str(profile.schedule.normal_departure_time),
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
        primary_travel_modes=[m.value for m in profile.primary_travel_modes],
        fallback_preference=profile.fallback_preference,
        notification_channel=profile.notification_channel.value,
        notification_cooldown_minutes=profile.notification_cooldown_minutes,
        monitoring_window_minutes=profile.monitoring_window_minutes,
        enabled=profile.enabled,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


def row_to_profile(row: CommuteProfileRow) -> CommuteProfile:
    return CommuteProfile(
        profile_id=row.id,
        user_id=row.user_id,
        profile_name=row.profile_name,
        timezone=row.timezone,
        origin_lat=row.origin_lat,
        origin_lon=row.origin_lon,
        destination_lat=row.destination_lat,
        destination_lon=row.destination_lon,
        required_arrival_time=_str_to_time(row.required_arrival_time),
        schedule=ProfileSchedule(
            days_of_week=tuple(int(d) for d in row.days_of_week),
            normal_departure_time=_str_to_time(row.normal_departure_time),
        ),
        route_ids=tuple(str(x) for x in row.route_ids),
        stop_ids=tuple(str(x) for x in row.stop_ids),
        agency_ids=tuple(str(x) for x in row.agency_ids),
        corridor_ids=tuple(str(x) for x in row.corridor_ids),
        max_acceptable_lateness_minutes=row.max_acceptable_lateness_minutes,
        arrival_buffer_minutes=row.arrival_buffer_minutes,
        minimum_transfer_slack_minutes=row.minimum_transfer_slack_minutes,
        maximum_walking_distance_meters=row.maximum_walking_distance_meters,
        maximum_transfers=row.maximum_transfers,
        weather_sensitivity=row.weather_sensitivity,
        accessibility_requirements=tuple(str(x) for x in row.accessibility_requirements),
        primary_travel_modes=tuple(TravelMode(m) for m in row.primary_travel_modes),
        fallback_preference=row.fallback_preference,
        notification_channel=NotificationChannel(row.notification_channel),
        notification_cooldown_minutes=row.notification_cooldown_minutes,
        monitoring_window_minutes=row.monitoring_window_minutes,
        enabled=row.enabled,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def event_to_row(event: CanonicalEvent) -> CanonicalEventRow:
    return CanonicalEventRow(
        event_id=event.event_id,
        source=event.source.value,
        source_entity_id=event.source_entity_id,
        source_timestamp=event.source_timestamp,
        observed_at=event.observed_at,
        received_at=event.received_at,
        entity_type=event.entity_type.value,
        agency_ids=list(event.agency_ids),
        route_ids=list(event.route_ids),
        trip_ids=list(event.trip_ids),
        stop_ids=list(event.stop_ids),
        corridor_ids=list(event.corridor_ids),
        geometry=event.geometry,
        severity=event.severity.value,
        payload=dict(event.payload),
        quality={
            "schema_valid": event.quality.schema_valid,
            "is_stale": event.quality.is_stale,
            "age_seconds": event.quality.age_seconds,
            "confidence": event.quality.confidence,
            "warnings": list(event.quality.warnings),
        },
        raw_payload_reference=event.raw_payload_reference,
    )


def row_to_event(row: CanonicalEventRow) -> CanonicalEvent:
    from commute_sentinel.domain.enums import EntityType, EventSeverity

    quality = row.quality or {}
    return CanonicalEvent(
        event_id=row.event_id,
        source=SourceKey(row.source),
        source_entity_id=row.source_entity_id,
        source_timestamp=row.source_timestamp,
        observed_at=row.observed_at,
        received_at=row.received_at,
        entity_type=EntityType(row.entity_type),
        agency_ids=tuple(str(x) for x in row.agency_ids),
        route_ids=tuple(str(x) for x in row.route_ids),
        trip_ids=tuple(str(x) for x in row.trip_ids),
        stop_ids=tuple(str(x) for x in row.stop_ids),
        corridor_ids=tuple(str(x) for x in row.corridor_ids),
        geometry=row.geometry,
        severity=EventSeverity(row.severity),
        payload=dict(row.payload),
        quality=EventQuality(
            schema_valid=bool(quality.get("schema_valid", True)),
            is_stale=bool(quality.get("is_stale", False)),
            age_seconds=int(quality.get("age_seconds", 0)),
            confidence=float(quality.get("confidence", 1.0)),
            warnings=tuple(str(w) for w in quality.get("warnings", [])),
        ),
        raw_payload_reference=row.raw_payload_reference,
    )


class SqlProfileRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def create(self, profile: CommuteProfile) -> CommuteProfile:
        async with self._session_factory() as session:
            user = await session.get(UserRow, profile.user_id)
            if user is None:
                session.add(UserRow(id=profile.user_id, display_name="default"))
            session.add(profile_to_row(profile))
            await session.commit()
            return profile

    async def get(self, profile_id: UUID) -> CommuteProfile | None:
        async with self._session_factory() as session:
            row = await session.get(CommuteProfileRow, profile_id)
            return row_to_profile(row) if row else None

    async def list_profiles(self, *, enabled_only: bool = False) -> list[CommuteProfile]:
        async with self._session_factory() as session:
            stmt = select(CommuteProfileRow)
            if enabled_only:
                stmt = stmt.where(CommuteProfileRow.enabled.is_(True))
            rows = (await session.execute(stmt)).scalars().all()
            return [row_to_profile(r) for r in rows]

    async def update(self, profile: CommuteProfile) -> CommuteProfile:
        async with self._session_factory() as session:
            row = await session.get(CommuteProfileRow, profile.profile_id)
            if row is None:
                raise KeyError(str(profile.profile_id))
            updated = profile_to_row(profile)
            for col in CommuteProfileRow.__table__.columns:
                if col.name == "id":
                    continue
                setattr(row, col.name, getattr(updated, col.name))
            await session.commit()
            return profile

    async def delete(self, profile_id: UUID) -> bool:
        async with self._session_factory() as session:
            row = await session.get(CommuteProfileRow, profile_id)
            if row is None:
                return False
            await session.delete(row)
            await session.commit()
            return True

    async def get_active_profiles(self) -> list[CommuteProfile]:
        return await self.list_profiles(enabled_only=True)


class SqlEventRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def save_events(self, events: list[CanonicalEvent]) -> int:
        if not events:
            return 0
        inserted = 0
        async with self._session_factory() as session:
            for event in events:
                existing = await session.get(CanonicalEventRow, event.event_id)
                if existing is None:
                    session.add(event_to_row(event))
                    inserted += 1
                else:
                    # Idempotent upsert of mutable fields
                    existing.observed_at = event.observed_at
                    existing.received_at = event.received_at
                    existing.payload = dict(event.payload)
                    existing.quality = {
                        "schema_valid": event.quality.schema_valid,
                        "is_stale": event.quality.is_stale,
                        "age_seconds": event.quality.age_seconds,
                        "confidence": event.quality.confidence,
                        "warnings": list(event.quality.warnings),
                    }
            await session.commit()
        return inserted

    async def get_recent_for_profile(
        self,
        profile: CommuteProfile,
        *,
        since: datetime,
    ) -> list[CanonicalEvent]:
        async with self._session_factory() as session:
            stmt = select(CanonicalEventRow).where(CanonicalEventRow.received_at >= since)
            rows = (await session.execute(stmt)).scalars().all()
            return [row_to_event(r) for r in rows]


class SqlAssessmentRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def save(self, assessment: CommuteAssessment) -> None:
        async with self._session_factory() as session:
            # Ensure snapshot row exists for FK
            snap = await session.get(CommuteSnapshotRow, assessment.snapshot_id)
            if snap is None:
                session.add(
                    CommuteSnapshotRow(
                        id=assessment.snapshot_id,
                        profile_id=assessment.profile_id,
                        evaluation_time=assessment.created_at,
                        confidence=assessment.confidence,
                        snapshot={"assessment_id": str(assessment.assessment_id)},
                    )
                )
            session.add(
                CommuteAssessmentRow(
                    id=assessment.assessment_id,
                    profile_id=assessment.profile_id,
                    snapshot_id=assessment.snapshot_id,
                    risk_score=assessment.risk_score,
                    risk_level=assessment.risk_level.value,
                    should_notify=assessment.should_notify,
                    predicted_departure=assessment.predicted_departure,
                    predicted_arrival=assessment.predicted_arrival,
                    estimated_lateness_minutes=assessment.estimated_lateness_minutes,
                    confidence=assessment.confidence,
                    reason_codes=[c.value for c in assessment.reason_codes],
                    human_readable_reasons=list(assessment.human_readable_reasons),
                    recommended_action=assessment.recommended_action.value,
                    alternatives=[
                        {
                            "alternative_id": a.alternative_id,
                            "departure": a.departure.isoformat(),
                            "arrival": a.arrival.isoformat(),
                            "duration_seconds": a.duration_seconds,
                            "transfers": a.transfers,
                            "walking_distance_meters": a.walking_distance_meters,
                            "route_ids": list(a.route_ids),
                            "summary": a.summary,
                        }
                        for a in assessment.alternatives
                    ],
                    evidence={
                        "matched_event_ids": list(assessment.evidence.matched_event_ids),
                        "max_delay_seconds": assessment.evidence.max_delay_seconds,
                        "cancelled": assessment.evidence.cancelled,
                        "reason_details": list(assessment.evidence.reason_details),
                        "fingerprint_inputs": list(assessment.evidence.fingerprint_inputs),
                    },
                    evidence_fingerprint=assessment.evidence_fingerprint,
                    created_at=assessment.created_at,
                )
            )
            await session.commit()

    async def get(self, assessment_id: UUID) -> CommuteAssessment | None:
        async with self._session_factory() as session:
            row = await session.get(CommuteAssessmentRow, assessment_id)
            return _row_to_assessment(row) if row else None

    async def get_current(self, profile_id: UUID) -> CommuteAssessment | None:
        async with self._session_factory() as session:
            stmt = (
                select(CommuteAssessmentRow)
                .where(CommuteAssessmentRow.profile_id == profile_id)
                .order_by(CommuteAssessmentRow.created_at.desc())
                .limit(1)
            )
            row = (await session.execute(stmt)).scalars().first()
            return _row_to_assessment(row) if row else None

    async def list_for_profile(
        self, profile_id: UUID, *, limit: int = 20
    ) -> list[CommuteAssessment]:
        async with self._session_factory() as session:
            stmt = (
                select(CommuteAssessmentRow)
                .where(CommuteAssessmentRow.profile_id == profile_id)
                .order_by(CommuteAssessmentRow.created_at.desc())
                .limit(limit)
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [_row_to_assessment(r) for r in rows]


def _row_to_assessment(row: CommuteAssessmentRow) -> CommuteAssessment:
    from datetime import datetime as dt

    alts: list[RouteAlternative] = []
    for raw in row.alternatives or []:
        alts.append(
            RouteAlternative(
                alternative_id=str(raw["alternative_id"]),
                departure=dt.fromisoformat(str(raw["departure"])),
                arrival=dt.fromisoformat(str(raw["arrival"])),
                duration_seconds=int(raw["duration_seconds"]),
                transfers=int(raw["transfers"]),
                walking_distance_meters=int(raw["walking_distance_meters"]),
                route_ids=tuple(str(x) for x in raw.get("route_ids", [])),
                legs=(),
                summary=str(raw.get("summary", "")),
            )
        )
    evidence_raw = row.evidence or {}
    return CommuteAssessment(
        assessment_id=row.id,
        profile_id=row.profile_id,
        snapshot_id=row.snapshot_id,
        risk_score=row.risk_score,
        risk_level=RiskLevel(row.risk_level),
        should_notify=row.should_notify,
        predicted_departure=row.predicted_departure,
        predicted_arrival=row.predicted_arrival,
        estimated_lateness_minutes=row.estimated_lateness_minutes,
        confidence=row.confidence,
        reason_codes=tuple(ReasonCode(c) for c in row.reason_codes),
        human_readable_reasons=tuple(str(x) for x in row.human_readable_reasons),
        recommended_action=RecommendedAction(row.recommended_action),
        alternatives=tuple(alts),
        evidence=AssessmentEvidence(
            matched_event_ids=tuple(str(x) for x in evidence_raw.get("matched_event_ids", [])),
            max_delay_seconds=int(evidence_raw.get("max_delay_seconds", 0)),
            cancelled=bool(evidence_raw.get("cancelled", False)),
            reason_details=tuple(str(x) for x in evidence_raw.get("reason_details", [])),
            source_statuses=(),
            fingerprint_inputs=tuple(str(x) for x in evidence_raw.get("fingerprint_inputs", [])),
        ),
        evidence_fingerprint=row.evidence_fingerprint,
        created_at=row.created_at,
    )


class SqlNotificationRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def save(self, notification: Notification) -> None:
        async with self._session_factory() as session:
            session.add(
                NotificationRow(
                    id=notification.notification_id,
                    assessment_id=notification.assessment_id,
                    profile_id=notification.profile_id,
                    channel=notification.channel.value,
                    title=notification.title,
                    body=notification.body,
                    fingerprint=notification.fingerprint,
                    created_at=notification.created_at,
                )
            )
            await session.commit()

    async def list_for_profile(self, profile_id: UUID, *, limit: int = 20) -> list[Notification]:
        async with self._session_factory() as session:
            stmt = (
                select(NotificationRow)
                .where(NotificationRow.profile_id == profile_id)
                .order_by(NotificationRow.created_at.desc())
                .limit(limit)
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [
                Notification(
                    notification_id=r.id,
                    assessment_id=r.assessment_id,
                    profile_id=r.profile_id,
                    channel=NotificationChannel(r.channel),
                    title=r.title,
                    body=r.body,
                    fingerprint=r.fingerprint,
                    created_at=r.created_at,
                )
                for r in rows
            ]

    async def find_by_fingerprint(self, profile_id: UUID, fingerprint: str) -> Notification | None:
        async with self._session_factory() as session:
            stmt = (
                select(NotificationRow)
                .where(
                    NotificationRow.profile_id == profile_id,
                    NotificationRow.fingerprint == fingerprint,
                )
                .order_by(NotificationRow.created_at.desc())
                .limit(1)
            )
            row = (await session.execute(stmt)).scalars().first()
            if row is None:
                return None
            return Notification(
                notification_id=row.id,
                assessment_id=row.assessment_id,
                profile_id=row.profile_id,
                channel=NotificationChannel(row.channel),
                title=row.title,
                body=row.body,
                fingerprint=row.fingerprint,
                created_at=row.created_at,
            )


class SqlSourceHealthRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def upsert(self, health: SourceHealth) -> None:
        async with self._session_factory() as session:
            row = await session.get(SourceHealthRow, health.source.value)
            if row is None:
                session.add(
                    SourceHealthRow(
                        source=health.source.value,
                        status=health.status.value,
                        last_success_at=health.last_success_at,
                        feed_age_seconds=health.feed_age_seconds,
                        error_category=health.error_category,
                        message=health.message,
                    )
                )
            else:
                row.status = health.status.value
                row.last_success_at = health.last_success_at
                row.feed_age_seconds = health.feed_age_seconds
                row.error_category = health.error_category
                row.message = health.message
            await session.commit()

    async def list_all(self) -> list[SourceHealth]:
        async with self._session_factory() as session:
            rows = (await session.execute(select(SourceHealthRow))).scalars().all()
            return [
                SourceHealth(
                    source=SourceKey(r.source),
                    status=SourceStatus(r.status),
                    last_success_at=r.last_success_at,
                    feed_age_seconds=r.feed_age_seconds,
                    error_category=r.error_category,
                    message=r.message,
                )
                for r in rows
            ]


class SqlDeadLetterRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def save(
        self,
        *,
        source: SourceKey,
        reason: str,
        payload_ref: str | None,
        details: dict[str, object],
    ) -> None:
        async with self._session_factory() as session:
            session.add(
                DeadLetterRow(
                    source=source.value,
                    reason=reason,
                    payload_ref=payload_ref,
                    details=details,
                )
            )
            await session.commit()


class SqlSnapshotRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def save(self, snapshot: CommuteSnapshot) -> None:
        async with self._session_factory() as session:
            session.add(
                CommuteSnapshotRow(
                    id=snapshot.snapshot_id,
                    profile_id=snapshot.profile_id,
                    evaluation_time=snapshot.evaluation_time,
                    confidence=snapshot.confidence,
                    snapshot={
                        "max_relevant_delay_seconds": snapshot.max_relevant_delay_seconds,
                        "cancelled_trip_ids": list(snapshot.cancelled_trip_ids),
                        "precipitation_probability": snapshot.precipitation_probability,
                        "source_statuses": [
                            {
                                "source": s.source.value,
                                "status": s.status.value,
                                "feed_age_seconds": s.feed_age_seconds,
                            }
                            for s in snapshot.source_statuses
                        ],
                    },
                )
            )
            await session.commit()
