from __future__ import annotations

from dataclasses import dataclass

import httpx

from commute_sentinel.application.services.evaluation import EvaluationService
from commute_sentinel.application.services.ingestion import IngestionService
from commute_sentinel.application.services.matching import ExactRouteMatcher
from commute_sentinel.application.services.notifications import NotificationPolicyService
from commute_sentinel.application.services.risk_engine import (
    DeterministicRiskEngine,
    SnapshotBuilder,
)
from commute_sentinel.config import Settings, get_settings
from commute_sentinel.domain.enums import NotificationChannel, SourceKey
from commute_sentinel.infrastructure.cache.redis_store import InMemoryDedupeStore, RedisDedupeStore
from commute_sentinel.infrastructure.llm.providers import (
    OllamaExplanationProvider,
    TemplateExplanationProvider,
)
from commute_sentinel.infrastructure.notifications.adapters import (
    ConsoleNotificationAdapter,
    WebhookNotificationAdapter,
)
from commute_sentinel.infrastructure.persistence.db import create_engine, create_session_factory
from commute_sentinel.infrastructure.persistence.repositories import (
    SqlAssessmentRepository,
    SqlDeadLetterRepository,
    SqlEventRepository,
    SqlNotificationRepository,
    SqlProfileRepository,
    SqlSnapshotRepository,
    SqlSourceHealthRepository,
)
from commute_sentinel.infrastructure.sources.nws.client import (
    NwsAlertsAdapter,
    NwsAlertsNormalizer,
    NwsClient,
    NwsForecastAdapter,
    NwsForecastNormalizer,
)
from commute_sentinel.infrastructure.sources.otp.planner import (
    DeterministicStubRoutePlanner,
    OpenTripPlannerClient,
    OpenTripPlannerRoutePlanner,
)
from commute_sentinel.infrastructure.sources.sf511.gtfs_rt import (
    Sf511GtfsRtClient,
    Sf511ServiceAlertsAdapter,
    Sf511ServiceAlertsNormalizer,
    Sf511TripUpdatesAdapter,
    Sf511TripUpdatesNormalizer,
)
from commute_sentinel.infrastructure.sources.sf511.traffic import (
    Sf511TrafficAdapter,
    Sf511TrafficClient,
    Sf511TrafficNormalizer,
    Sf511WzdxAdapter,
    Sf511WzdxNormalizer,
)
from commute_sentinel.infrastructure.sources.synthetic import (
    SyntheticDelayAdapter,
    SyntheticDelayNormalizer,
)


@dataclass
class AppContainer:
    settings: Settings
    profiles: SqlProfileRepository
    events: SqlEventRepository
    assessments: SqlAssessmentRepository
    snapshots: SqlSnapshotRepository
    health: SqlSourceHealthRepository
    notifications: SqlNotificationRepository
    ingestion: IngestionService
    evaluation: EvaluationService
    http: httpx.AsyncClient
    engine: object
    session_factory: object


def build_container(
    settings: Settings | None = None,
    *,
    database_url: str | None = None,
    synthetic_delay_seconds: int = 0,
    use_memory_dedupe: bool = False,
) -> AppContainer:
    settings = settings or get_settings()
    db_url = database_url or settings.database_url
    engine = create_engine(db_url)
    session_factory = create_session_factory(engine)
    http = httpx.AsyncClient(timeout=30.0)

    profiles = SqlProfileRepository(session_factory)
    events = SqlEventRepository(session_factory)
    assessments = SqlAssessmentRepository(session_factory)
    snapshots = SqlSnapshotRepository(session_factory)
    health = SqlSourceHealthRepository(session_factory)
    notifications = SqlNotificationRepository(session_factory)
    dead_letters = SqlDeadLetterRepository(session_factory)

    dedupe: InMemoryDedupeStore | RedisDedupeStore
    if use_memory_dedupe:
        dedupe = InMemoryDedupeStore()
    else:
        try:
            dedupe = RedisDedupeStore(settings.redis_url)
        except Exception:  # noqa: BLE001
            dedupe = InMemoryDedupeStore()

    gtfs_client = Sf511GtfsRtClient(
        base_url=settings.api_511_base_url,
        api_key=settings.api_511_key,
        http_client=http,
    )
    traffic_client = Sf511TrafficClient(
        base_url=settings.api_511_base_url,
        api_key=settings.api_511_key,
        http_client=http,
    )
    nws_client = NwsClient(
        base_url=settings.nws_base_url,
        user_agent=settings.nws_user_agent_header,
        http_client=http,
    )

    agency = settings.agency_list[0] if settings.agency_list else "RG"
    adapters = {
        SourceKey.SF511_TRIP_UPDATES: Sf511TripUpdatesAdapter(gtfs_client, agency=agency),
        SourceKey.SF511_SERVICE_ALERTS: Sf511ServiceAlertsAdapter(gtfs_client, agency=agency),
        SourceKey.SF511_TRAFFIC: Sf511TrafficAdapter(traffic_client),
        SourceKey.SF511_WZDX: Sf511WzdxAdapter(traffic_client),
        SourceKey.NWS_FORECAST: NwsForecastAdapter(nws_client, cache=dedupe),
        SourceKey.NWS_ALERTS: NwsAlertsAdapter(nws_client),
        SourceKey.SYNTHETIC: SyntheticDelayAdapter(delay_seconds=synthetic_delay_seconds),
    }
    normalizers = {
        SourceKey.SF511_TRIP_UPDATES: Sf511TripUpdatesNormalizer(),
        SourceKey.SF511_SERVICE_ALERTS: Sf511ServiceAlertsNormalizer(),
        SourceKey.SF511_TRAFFIC: Sf511TrafficNormalizer(),
        SourceKey.SF511_WZDX: Sf511WzdxNormalizer(),
        SourceKey.NWS_FORECAST: NwsForecastNormalizer(),
        SourceKey.NWS_ALERTS: NwsAlertsNormalizer(),
        SourceKey.SYNTHETIC: SyntheticDelayNormalizer(),
    }

    ingestion = IngestionService(
        adapters=adapters,  # type: ignore[arg-type]
        normalizers=normalizers,  # type: ignore[arg-type]
        event_repo=events,
        health_repo=health,
        dead_letter_repo=dead_letters,
    )

    stub = DeterministicStubRoutePlanner()
    if settings.otp_enabled:
        planner: object = OpenTripPlannerRoutePlanner(
            OpenTripPlannerClient(base_url=settings.otp_base_url, http_client=http),
            fallback=stub,
        )
    else:
        planner = stub

    template = TemplateExplanationProvider()
    if settings.llm_provider == "ollama":
        explainer: object = OllamaExplanationProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            fallback=template,
            http_client=http,
        )
    else:
        explainer = template

    notify_adapters: dict[NotificationChannel, object] = {
        NotificationChannel.CONSOLE: ConsoleNotificationAdapter(),
        NotificationChannel.WEBHOOK: WebhookNotificationAdapter(
            settings.alert_webhook_url, http_client=http
        ),
    }
    notification_service = NotificationPolicyService(
        notification_repo=notifications,
        dedupe_store=dedupe,
        adapters=notify_adapters,
    )

    evaluation = EvaluationService(
        profile_repo=profiles,
        event_repo=events,
        assessment_repo=assessments,
        snapshot_repo=snapshots,
        health_repo=health,
        matcher=ExactRouteMatcher(),
        risk_engine=DeterministicRiskEngine(),
        snapshot_builder=SnapshotBuilder(),
        route_planner=planner,
        explanation_provider=explainer,
        notification_service=notification_service,
        ingestion_service=ingestion,
    )

    return AppContainer(
        settings=settings,
        profiles=profiles,
        events=events,
        assessments=assessments,
        snapshots=snapshots,
        health=health,
        notifications=notifications,
        ingestion=ingestion,
        evaluation=evaluation,
        http=http,
        engine=engine,
        session_factory=session_factory,
    )
