from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from commute_sentinel.domain.enums import SourceKey
from commute_sentinel.domain.models import (
    AssessmentEvidence,
    CanonicalEvent,
    CommuteAssessment,
    CommuteProfile,
    CommuteSnapshot,
    DeliveryResult,
    Explanation,
    MatchedEvent,
    Notification,
    RouteAlternative,
    SourceHealth,
)


@dataclass(frozen=True, slots=True)
class FetchContext:
    correlation_id: str
    requested_at: datetime
    agency_ids: tuple[str, ...] = ()
    latitude: float | None = None
    longitude: float | None = None


@dataclass(frozen=True, slots=True)
class RawSourceResult:
    source: SourceKey
    fetched_at: datetime
    content_type: str
    payload: bytes
    http_status: int
    headers: dict[str, str]
    source_timestamp: datetime | None = None


@dataclass(frozen=True, slots=True)
class RoutePlanningRequest:
    profile: CommuteProfile
    earliest_departure: datetime
    required_arrival: datetime
    max_transfers: int
    max_walk_meters: int


class SourceAdapter(Protocol):
    source: SourceKey

    async def fetch(self, context: FetchContext) -> RawSourceResult: ...


class SourceNormalizer(Protocol):
    source: SourceKey

    def normalize(self, raw: RawSourceResult) -> list[CanonicalEvent]: ...


class EventRepository(Protocol):
    async def save_events(self, events: list[CanonicalEvent]) -> int: ...

    async def get_recent_for_profile(
        self,
        profile: CommuteProfile,
        *,
        since: datetime,
    ) -> list[CanonicalEvent]: ...


class ProfileRepository(Protocol):
    async def create(self, profile: CommuteProfile) -> CommuteProfile: ...

    async def get(self, profile_id: UUID) -> CommuteProfile | None: ...

    async def list_profiles(self, *, enabled_only: bool = False) -> list[CommuteProfile]: ...

    async def update(self, profile: CommuteProfile) -> CommuteProfile: ...

    async def delete(self, profile_id: UUID) -> bool: ...

    async def get_active_profiles(self) -> list[CommuteProfile]: ...


class AssessmentRepository(Protocol):
    async def save(self, assessment: CommuteAssessment) -> None: ...

    async def get(self, assessment_id: UUID) -> CommuteAssessment | None: ...

    async def get_current(self, profile_id: UUID) -> CommuteAssessment | None: ...

    async def list_for_profile(
        self, profile_id: UUID, *, limit: int = 20
    ) -> list[CommuteAssessment]: ...


class SnapshotRepository(Protocol):
    async def save(self, snapshot: CommuteSnapshot) -> None: ...


class NotificationRepository(Protocol):
    async def save(self, notification: Notification) -> None: ...

    async def list_for_profile(
        self, profile_id: UUID, *, limit: int = 20
    ) -> list[Notification]: ...

    async def find_by_fingerprint(
        self, profile_id: UUID, fingerprint: str
    ) -> Notification | None: ...


class SourceHealthRepository(Protocol):
    async def upsert(self, health: SourceHealth) -> None: ...

    async def list_all(self) -> list[SourceHealth]: ...


class DeadLetterRepository(Protocol):
    async def save(
        self,
        *,
        source: SourceKey,
        reason: str,
        payload_ref: str | None,
        details: dict[str, object],
    ) -> None: ...


class RouteMatcher(Protocol):
    def match(
        self,
        profile: CommuteProfile,
        events: list[CanonicalEvent],
    ) -> list[MatchedEvent]: ...


class RiskEngine(Protocol):
    def assess(
        self,
        profile: CommuteProfile,
        matched_events: list[MatchedEvent],
        route_plan: list[RouteAlternative] | None,
        *,
        snapshot: CommuteSnapshot,
    ) -> CommuteAssessment: ...


class RoutePlanner(Protocol):
    async def plan(self, request: RoutePlanningRequest) -> list[RouteAlternative]: ...


class ExplanationProvider(Protocol):
    async def explain(
        self, evidence: AssessmentEvidence, assessment: CommuteAssessment
    ) -> Explanation: ...


class NotificationAdapter(Protocol):
    channel: str

    async def send(self, notification: Notification) -> DeliveryResult: ...


class DedupeStore(Protocol):
    async def seen_recently(self, key: str, *, ttl_seconds: int) -> bool: ...

    async def mark(self, key: str, *, ttl_seconds: int) -> None: ...
