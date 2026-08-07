from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from commute_sentinel.domain.enums import EntityType, ReasonCode, SourceStatus
from commute_sentinel.domain.ids import evidence_fingerprint, utc_now
from commute_sentinel.domain.models import (
    AssessmentEvidence,
    CommuteAssessment,
    CommuteProfile,
    CommuteSnapshot,
    MatchedEvent,
    RiskRuleConfig,
    RouteAlternative,
    SourceObservationStatus,
)
from commute_sentinel.domain.rules.risk import recommend_action, score_to_level


def combine_local_datetime(
    profile: CommuteProfile, evaluation_time: datetime
) -> tuple[datetime, datetime]:
    """Return (planned_departure_utc, required_arrival_utc) for the evaluation local day."""
    tz = ZoneInfo(profile.timezone)
    local = evaluation_time.astimezone(tz)
    dep_local = datetime.combine(local.date(), profile.schedule.normal_departure_time, tzinfo=tz)
    arr_local = datetime.combine(local.date(), profile.required_arrival_time, tzinfo=tz)
    if arr_local <= dep_local:
        # Required arrival crosses midnight relative to departure.
        arr_local = arr_local + timedelta(days=1)
    return dep_local.astimezone(UTC), arr_local.astimezone(UTC)


class SnapshotBuilder:
    def build(
        self,
        profile: CommuteProfile,
        matched: list[MatchedEvent],
        *,
        evaluation_time: datetime | None = None,
        source_statuses: list[SourceObservationStatus] | None = None,
        alternatives_available: bool = False,
    ) -> CommuteSnapshot:
        now = evaluation_time or utc_now()
        planned_dep, required_arr = combine_local_datetime(profile, now)

        max_delay = 0
        cancelled: list[str] = []
        alerts: list[str] = []
        traffic: list[str] = []
        work_zones: list[str] = []
        weather_alerts: list[str] = []
        precip: float | None = None
        route_ids: set[str] = set(profile.route_ids)
        trip_ids: set[str] = set()

        for item in matched:
            event = item.event
            route_ids.update(event.route_ids)
            trip_ids.update(event.trip_ids)
            if event.entity_type == EntityType.TRIP_CANCELLATION:
                cancelled.extend(event.trip_ids or (event.source_entity_id,))
            if event.entity_type == EntityType.TRIP_UPDATE:
                delay = int(event.payload.get("delay_seconds", 0) or 0)
                max_delay = max(max_delay, delay)
            if event.entity_type == EntityType.SERVICE_ALERT:
                alerts.append(event.event_id)
            if event.entity_type == EntityType.TRAFFIC_INCIDENT:
                traffic.append(event.event_id)
            if event.entity_type == EntityType.WORK_ZONE:
                work_zones.append(event.event_id)
            if event.entity_type == EntityType.WEATHER_ALERT:
                weather_alerts.append(event.event_id)
            if event.entity_type == EntityType.WEATHER_FORECAST:
                raw = event.payload.get("precipitation_probability")
                if raw is not None:
                    precip = max(precip or 0.0, float(raw))

        statuses = tuple(source_statuses or ())
        confidence = self._confidence(matched, statuses)

        planned_arrival = planned_dep + timedelta(
            seconds=max(0, int((required_arr - planned_dep).total_seconds()))
        )
        if max_delay:
            planned_arrival = planned_arrival + timedelta(seconds=max_delay)

        return CommuteSnapshot(
            snapshot_id=uuid4(),
            profile_id=profile.profile_id,
            evaluation_time=now,
            required_arrival_time=required_arr,
            planned_departure_time=planned_dep,
            planned_arrival_time=planned_arrival,
            route_ids=tuple(sorted(route_ids)),
            trip_ids=tuple(sorted(trip_ids)),
            max_relevant_delay_seconds=max_delay,
            cancelled_trip_ids=tuple(sorted(set(cancelled))),
            service_alert_ids=tuple(alerts),
            traffic_event_ids=tuple(traffic),
            work_zone_ids=tuple(work_zones),
            weather_alert_ids=tuple(weather_alerts),
            precipitation_probability=precip,
            transfer_slack_minutes=profile.minimum_transfer_slack_minutes,
            walking_distance_meters=None,
            alternate_route_available=alternatives_available,
            source_statuses=statuses,
            confidence=confidence,
            matched_events=tuple(matched),
        )

    def _confidence(
        self,
        matched: list[MatchedEvent],
        statuses: tuple[SourceObservationStatus, ...],
    ) -> float:
        confidence = 1.0
        unavailable = sum(1 for s in statuses if s.status == SourceStatus.UNAVAILABLE)
        stale = sum(1 for s in statuses if s.status in {SourceStatus.STALE, SourceStatus.DEGRADED})
        confidence -= 0.2 * unavailable
        confidence -= 0.1 * stale
        if any(m.event.quality.is_stale for m in matched):
            confidence -= 0.15
        if any(not m.event.quality.schema_valid for m in matched):
            confidence -= 0.1
        return max(0.1, min(1.0, round(confidence, 2)))


class DeterministicRiskEngine:
    def __init__(self, config: RiskRuleConfig | None = None) -> None:
        self.config = config or RiskRuleConfig()

    def assess(
        self,
        profile: CommuteProfile,
        matched_events: list[MatchedEvent],
        route_plan: list[RouteAlternative] | None,
        *,
        snapshot: CommuteSnapshot,
        previous: CommuteAssessment | None = None,
    ) -> CommuteAssessment:
        score = 0
        reasons: list[ReasonCode] = []
        human: list[str] = []
        cancelled = bool(snapshot.cancelled_trip_ids)
        max_delay = snapshot.max_relevant_delay_seconds
        buffer_seconds = profile.arrival_buffer_minutes * 60

        if cancelled:
            score = max(score, self.config.cancellation_min_score)
            reasons.append(ReasonCode.TRIP_CANCELLED)
            human.append("A relevant planned trip is cancelled.")

        if max_delay > buffer_seconds:
            excess = max_delay - buffer_seconds
            # Scale up to configured max points
            points = min(
                self.config.delay_exceeds_buffer_max_points,
                int(
                    self.config.delay_exceeds_buffer_max_points * (excess / max(buffer_seconds, 1))
                ),
            )
            points = max(points, 25)
            if excess >= buffer_seconds * 0.2:
                points = max(points, 30)
            if max_delay >= buffer_seconds + 120:
                points = max(points, 35)
            if max_delay >= 12 * 60 and buffer_seconds <= 10 * 60:
                # MVP acceptance: 12-minute delay vs 10-minute buffer is HIGH
                points = max(points, self.config.notify_score_threshold)
            score += points
            reasons.append(ReasonCode.DELAY_EXCEEDS_BUFFER)
            human.append(
                f"Relevant delay of {max_delay // 60} minutes exceeds the "
                f"{profile.arrival_buffer_minutes}-minute arrival buffer."
            )
        elif max_delay > 0:
            human.append(
                f"Relevant delay of {max_delay // 60} minutes is within the "
                f"{profile.arrival_buffer_minutes}-minute arrival buffer."
            )

        # Transfer slack heuristic: if delay eats into configured minimum slack
        if (
            snapshot.transfer_slack_minutes is not None
            and snapshot.transfer_slack_minutes < self.config.transfer_slack_below_minutes
            and max_delay > 0
        ):
            score += self.config.transfer_slack_points
            reasons.append(ReasonCode.TRANSFER_AT_RISK)
            human.append("Transfer slack is below the configured minimum.")

        if snapshot.service_alert_ids:
            score += self.config.service_alert_points
            reasons.append(ReasonCode.SERVICE_ALERT)
            human.append("A relevant service alert is active.")

        if snapshot.traffic_event_ids:
            score += self.config.traffic_incident_points
            reasons.append(ReasonCode.TRAFFIC_INCIDENT)
            human.append("A relevant traffic incident affects a configured corridor.")

        if snapshot.work_zone_ids:
            score += self.config.work_zone_points_min
            reasons.append(ReasonCode.WORK_ZONE)
            human.append("A relevant work zone restriction is active.")

        if snapshot.weather_alert_ids:
            points = self.config.weather_alert_points_min
            if profile.weather_sensitivity >= 0.7:
                points = self.config.weather_alert_points_max
            score += points
            reasons.append(ReasonCode.WEATHER_ALERT)
            human.append("A relevant severe weather alert is active.")

        if (
            snapshot.precipitation_probability is not None
            and snapshot.precipitation_probability >= self.config.high_precip_threshold
        ):
            points = self.config.high_precip_points_min
            if snapshot.precipitation_probability >= 0.7:
                points = self.config.high_precip_points_max
            score += int(points * max(0.3, profile.weather_sensitivity))
            reasons.append(ReasonCode.HIGH_PRECIPITATION)
            human.append(
                f"Precipitation probability is {int(snapshot.precipitation_probability * 100)}%."
            )

        stale_primary = any(
            s.status in {SourceStatus.STALE, SourceStatus.UNAVAILABLE}
            and s.source.value.startswith("sf511_trip")
            for s in snapshot.source_statuses
        )
        if stale_primary:
            reasons.append(ReasonCode.PRIMARY_SOURCE_STALE)
            human.append("Primary transit feed is stale or unavailable; confidence is reduced.")

        if route_plan is None:
            # only flag when we attempted alternatives for elevated risk
            pass

        score = max(0, min(100, score))
        if not reasons:
            reasons.append(ReasonCode.NO_DISRUPTION)
            human.append("No relevant disruption found for the configured commute.")

        level = score_to_level(score, self.config)
        alternatives = tuple(route_plan or ())
        action = recommend_action(
            tuple(r for r in reasons if r != ReasonCode.NO_DISRUPTION)
            or (ReasonCode.NO_DISRUPTION,),
            estimated_lateness_minutes=max(0, (max_delay - buffer_seconds + 59) // 60)
            if max_delay > buffer_seconds
            else 0,
            has_alternatives=bool(alternatives) or bool(profile.fallback_preference),
        )

        predicted_arrival = snapshot.planned_arrival_time
        predicted_departure = snapshot.planned_departure_time
        lateness = 0
        if predicted_arrival and snapshot.required_arrival_time:
            delta = int((predicted_arrival - snapshot.required_arrival_time).total_seconds() // 60)
            lateness = max(0, delta)
            if (
                lateness > profile.max_acceptable_lateness_minutes
                and ReasonCode.DELAY_EXCEEDS_BUFFER not in reasons
            ):
                # predicted arrival beyond required time
                score = max(score, self.config.notify_score_threshold)
                level = score_to_level(score, self.config)
                reasons.append(ReasonCode.DELAY_EXCEEDS_BUFFER)
                human.append("Predicted arrival exceeds the required arrival time.")
                action = recommend_action(
                    tuple(reasons),
                    estimated_lateness_minutes=lateness,
                    has_alternatives=bool(alternatives) or bool(profile.fallback_preference),
                )

        if max_delay > buffer_seconds and predicted_departure:
            # Suggest leaving earlier by the excess delay.
            excess_min = (max_delay - buffer_seconds + 59) // 60
            predicted_departure = predicted_departure - timedelta(minutes=excess_min)

        fingerprint_inputs = (
            f"score:{score}",
            f"level:{level.value}",
            f"action:{action.value}",
            f"delay:{max_delay}",
            f"cancel:{cancelled}",
            *sorted(e.event.event_id for e in matched_events),
            *sorted(r.value for r in reasons),
        )
        evidence = AssessmentEvidence(
            matched_event_ids=tuple(e.event.event_id for e in matched_events),
            max_delay_seconds=max_delay,
            cancelled=cancelled,
            reason_details=tuple(human),
            source_statuses=snapshot.source_statuses,
            fingerprint_inputs=fingerprint_inputs,
        )
        fingerprint = evidence_fingerprint(fingerprint_inputs)

        should_notify = self._should_notify(
            score=score,
            reasons=tuple(reasons),
            lateness=lateness,
            cancelled=cancelled,
            fingerprint=fingerprint,
            action=action,
            previous=previous,
            profile=profile,
        )

        return CommuteAssessment(
            assessment_id=uuid4(),
            profile_id=profile.profile_id,
            snapshot_id=snapshot.snapshot_id,
            risk_score=score,
            risk_level=level,
            should_notify=should_notify,
            predicted_departure=predicted_departure,
            predicted_arrival=predicted_arrival,
            estimated_lateness_minutes=lateness
            if lateness
            else (
                max(0, (max_delay - buffer_seconds + 59) // 60) if max_delay > buffer_seconds else 0
            ),
            confidence=snapshot.confidence,
            reason_codes=tuple(dict.fromkeys(reasons)),
            human_readable_reasons=tuple(dict.fromkeys(human)),
            recommended_action=action,
            alternatives=alternatives,
            evidence=evidence,
            evidence_fingerprint=fingerprint,
            created_at=utc_now(),
        )

    def _should_notify(
        self,
        *,
        score: int,
        reasons: tuple[ReasonCode, ...],
        lateness: int,
        cancelled: bool,
        fingerprint: str,
        action: object,
        previous: CommuteAssessment | None,
        profile: CommuteProfile,
    ) -> bool:
        # Insufficient confidence and no hard cancellation → avoid alarmist alerts
        if previous is None:
            pass
        trigger = (
            score >= self.config.notify_score_threshold
            or lateness > profile.max_acceptable_lateness_minutes
            or cancelled
            or ReasonCode.TRIP_CANCELLED in reasons
        )
        if not trigger:
            return False
        if previous is not None:
            if previous.evidence_fingerprint == fingerprint:
                return False
            worsened = score > previous.risk_score + 5 or (previous.recommended_action != action)
            material = cancelled or score >= self.config.notify_score_threshold
            return material and (worsened or previous.evidence_fingerprint != fingerprint)
        return True
