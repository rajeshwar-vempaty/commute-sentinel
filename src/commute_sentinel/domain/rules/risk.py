from __future__ import annotations

from commute_sentinel.domain.enums import ReasonCode, RecommendedAction, RiskLevel
from commute_sentinel.domain.models import RiskRuleConfig


def score_to_level(score: int, config: RiskRuleConfig | None = None) -> RiskLevel:
    cfg = config or RiskRuleConfig()
    clamped = max(0, min(100, score))
    if clamped <= cfg.normal_max:
        return RiskLevel.NORMAL
    if clamped <= cfg.elevated_max:
        return RiskLevel.ELEVATED
    if clamped <= cfg.high_max:
        return RiskLevel.HIGH
    return RiskLevel.CRITICAL


def recommend_action(
    reason_codes: tuple[ReasonCode, ...],
    *,
    estimated_lateness_minutes: int,
    has_alternatives: bool,
) -> RecommendedAction:
    if ReasonCode.TRIP_CANCELLED in reason_codes:
        return (
            RecommendedAction.USE_FALLBACK if has_alternatives else RecommendedAction.LEAVE_EARLIER
        )
    if ReasonCode.DELAY_EXCEEDS_BUFFER in reason_codes or estimated_lateness_minutes > 0:
        return RecommendedAction.LEAVE_EARLIER
    if ReasonCode.TRAFFIC_INCIDENT in reason_codes or ReasonCode.WORK_ZONE in reason_codes:
        return RecommendedAction.AVOID_CORRIDOR
    if ReasonCode.TRANSFER_AT_RISK in reason_codes:
        return RecommendedAction.INCREASE_BUFFER
    if ReasonCode.SERVICE_ALERT in reason_codes and has_alternatives:
        return RecommendedAction.DIFFERENT_DEPARTURE
    return RecommendedAction.NO_ACTION
