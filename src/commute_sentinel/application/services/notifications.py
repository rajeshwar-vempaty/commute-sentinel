from __future__ import annotations

from datetime import timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from commute_sentinel.domain.enums import DeliveryStatus, NotificationChannel
from commute_sentinel.domain.ids import utc_now
from commute_sentinel.domain.models import (
    CommuteAssessment,
    CommuteProfile,
    DeliveryResult,
    Notification,
)
from commute_sentinel.observability.logging import get_logger

logger = get_logger(__name__)


def format_notification_body(
    assessment: CommuteAssessment, profile: CommuteProfile
) -> tuple[str, str]:
    tz = ZoneInfo(profile.timezone)
    title = f"Commute risk: {assessment.risk_level.value}"
    lines = [
        title,
        "",
    ]
    if assessment.human_readable_reasons:
        lines.append(assessment.human_readable_reasons[0])
        lines.append("")
    lines.append("Recommended action:")
    action = assessment.recommended_action.value.replace("_", " ")
    if assessment.predicted_departure is not None:
        local_dep = assessment.predicted_departure.astimezone(tz).strftime("%-I:%M %p")
        lines.append(f"{action.capitalize()}. Leave by {local_dep}.")
    else:
        lines.append(action.capitalize() + ".")
    lines.append("")
    lines.append("Evidence:")
    for reason in assessment.human_readable_reasons[:4]:
        lines.append(f"- {reason}")
    checked = assessment.created_at.astimezone(tz).strftime("%-I:%M %p")
    lines.append(f"- Data checked at {checked}")
    if assessment.confidence < 0.8:
        lines.append(f"- Confidence degraded ({assessment.confidence:.2f})")
    return title, "\n".join(lines)


class NotificationPolicyService:
    def __init__(
        self,
        *,
        notification_repo: object,
        dedupe_store: object,
        adapters: dict[NotificationChannel, object],
    ) -> None:
        self._notification_repo = notification_repo
        self._dedupe_store = dedupe_store
        self._adapters = adapters

    async def maybe_notify(
        self,
        profile: CommuteProfile,
        assessment: CommuteAssessment,
    ) -> Notification | None:
        if not assessment.should_notify:
            return None

        fingerprint = assessment.evidence_fingerprint
        cooldown = profile.notification_cooldown_minutes * 60
        dedupe_key = f"notify:{profile.profile_id}:{fingerprint}"

        if await self._dedupe_store.seen_recently(dedupe_key, ttl_seconds=cooldown):  # type: ignore[attr-defined]
            logger.info("notification_suppressed_duplicate", profile_id=str(profile.profile_id))
            return None

        existing = await self._notification_repo.find_by_fingerprint(
            profile.profile_id, fingerprint
        )  # type: ignore[attr-defined]
        if existing is not None and existing.created_at >= utc_now() - timedelta(
            minutes=profile.notification_cooldown_minutes
        ):
            return None

        title, body = format_notification_body(assessment, profile)
        notification = Notification(
            notification_id=uuid4(),
            assessment_id=assessment.assessment_id,
            profile_id=profile.profile_id,
            channel=profile.notification_channel,
            title=title,
            body=body,
            fingerprint=fingerprint,
            created_at=utc_now(),
        )
        await self._notification_repo.save(notification)  # type: ignore[attr-defined]

        adapter = self._adapters.get(profile.notification_channel)
        if adapter is None:
            adapter = self._adapters.get(NotificationChannel.CONSOLE)
        if adapter is not None:
            result: DeliveryResult = await adapter.send(notification)  # type: ignore[attr-defined]
            logger.info(
                "notification_delivery",
                status=result.status.value,
                detail=result.detail,
                notification_id=str(notification.notification_id),
            )
            if result.status == DeliveryStatus.FAILED and result.attempt < 3:
                # one immediate retry for transient failures
                result = await adapter.send(notification)  # type: ignore[attr-defined]

        await self._dedupe_store.mark(dedupe_key, ttl_seconds=cooldown)  # type: ignore[attr-defined]
        return notification
