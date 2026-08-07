from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from commute_sentinel.application.ports import RoutePlanningRequest
from commute_sentinel.application.services.matching import ExactRouteMatcher
from commute_sentinel.application.services.notifications import NotificationPolicyService
from commute_sentinel.application.services.risk_engine import (
    DeterministicRiskEngine,
    SnapshotBuilder,
)
from commute_sentinel.domain.enums import SourceKey, SourceStatus
from commute_sentinel.domain.exceptions import NotFoundError
from commute_sentinel.domain.ids import utc_now
from commute_sentinel.domain.models import (
    CommuteAssessment,
    Notification,
    SourceObservationStatus,
)
from commute_sentinel.observability.metrics import ASSESSMENTS


class EvaluationService:
    def __init__(
        self,
        *,
        profile_repo: object,
        event_repo: object,
        assessment_repo: object,
        snapshot_repo: object,
        health_repo: object,
        matcher: ExactRouteMatcher,
        risk_engine: DeterministicRiskEngine,
        snapshot_builder: SnapshotBuilder,
        route_planner: object,
        explanation_provider: object,
        notification_service: NotificationPolicyService,
        ingestion_service: object | None = None,
    ) -> None:
        self._profiles = profile_repo
        self._events = event_repo
        self._assessments = assessment_repo
        self._snapshots = snapshot_repo
        self._health = health_repo
        self._matcher = matcher
        self._risk = risk_engine
        self._snapshots_builder = snapshot_builder
        self._planner = route_planner
        self._explainer = explanation_provider
        self._notifications = notification_service
        self._ingestion = ingestion_service

    async def evaluate_profile(
        self,
        profile_id: UUID,
        *,
        run_ingestion: bool = False,
    ) -> tuple[CommuteAssessment, Notification | None]:
        profile = await self._profiles.get(profile_id)  # type: ignore[attr-defined]
        if profile is None:
            raise NotFoundError(f"Profile {profile_id} not found")

        if run_ingestion and self._ingestion is not None:
            await self._ingestion.run_all(  # type: ignore[attr-defined]
                [
                    SourceKey.SF511_TRIP_UPDATES,
                    SourceKey.SF511_SERVICE_ALERTS,
                    SourceKey.SF511_TRAFFIC,
                    SourceKey.SF511_WZDX,
                    SourceKey.NWS_FORECAST,
                    SourceKey.NWS_ALERTS,
                    SourceKey.SYNTHETIC,
                ],
                latitude=profile.origin_lat,
                longitude=profile.origin_lon,
                agency_ids=profile.agency_ids or ("RG",),
            )

        since = utc_now() - timedelta(hours=6)
        events = await self._events.get_recent_for_profile(profile, since=since)  # type: ignore[attr-defined]
        matched = self._matcher.match(profile, events)
        health_rows = await self._health.list_all()  # type: ignore[attr-defined]
        statuses = [
            SourceObservationStatus(
                source=h.source,
                status=h.status,
                feed_age_seconds=h.feed_age_seconds,
                message=h.message,
            )
            for h in health_rows
        ]
        if not statuses:
            statuses = [
                SourceObservationStatus(
                    source=SourceKey.SYNTHETIC,
                    status=SourceStatus.NO_RELEVANT_ENTITIES
                    if not events
                    else SourceStatus.HEALTHY,
                    feed_age_seconds=0,
                )
            ]

        previous = await self._assessments.get_current(profile.profile_id)  # type: ignore[attr-defined]
        snapshot = self._snapshots_builder.build(
            profile,
            matched,
            source_statuses=statuses,
        )

        alternatives = []
        preliminary = self._risk.assess(
            profile, matched, None, snapshot=snapshot, previous=previous
        )
        if (
            preliminary.risk_score >= 50
            or preliminary.reason_codes
            and any(c.value == "TRIP_CANCELLED" for c in preliminary.reason_codes)
        ):
            try:
                alternatives = await self._planner.plan(  # type: ignore[attr-defined]
                    RoutePlanningRequest(
                        profile=profile,
                        earliest_departure=snapshot.planned_departure_time or utc_now(),
                        required_arrival=snapshot.required_arrival_time,
                        max_transfers=profile.maximum_transfers,
                        max_walk_meters=profile.maximum_walking_distance_meters,
                    )
                )
            except Exception:  # noqa: BLE001
                alternatives = []
            snapshot = self._snapshots_builder.build(
                profile,
                matched,
                source_statuses=statuses,
                alternatives_available=bool(alternatives),
            )

        assessment = self._risk.assess(
            profile,
            matched,
            alternatives,
            snapshot=snapshot,
            previous=previous,
        )
        # Optional explanation (does not invent facts)
        await self._explainer.explain(assessment.evidence, assessment)  # type: ignore[attr-defined]

        await self._snapshots.save(snapshot)  # type: ignore[attr-defined]
        await self._assessments.save(assessment)  # type: ignore[attr-defined]
        ASSESSMENTS.labels(risk_level=assessment.risk_level.value).inc()
        notification = await self._notifications.maybe_notify(profile, assessment)
        return assessment, notification

    async def get_current(self, profile_id: UUID) -> CommuteAssessment | None:
        return await self._assessments.get_current(profile_id)  # type: ignore[attr-defined]
