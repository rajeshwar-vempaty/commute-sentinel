from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from commute_sentinel.application.dto import (
    AssessmentResponse,
    ErrorEnvelope,
    NotificationResponse,
    ProfileCreateRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    RouteAlternativeResponse,
    SourceHealthResponse,
    profile_from_create,
)
from commute_sentinel.domain.exceptions import (
    AuthorizationError,
    CommuteSentinelError,
    NotFoundError,
)
from commute_sentinel.domain.ids import utc_now
from commute_sentinel.infrastructure.container import AppContainer, build_container
from commute_sentinel.infrastructure.persistence.db import create_all
from commute_sentinel.observability.logging import configure_logging, get_logger

logger = get_logger(__name__)


def assessment_to_response(assessment: Any) -> AssessmentResponse:
    return AssessmentResponse(
        assessment_id=assessment.assessment_id,
        profile_id=assessment.profile_id,
        snapshot_id=assessment.snapshot_id,
        risk_score=assessment.risk_score,
        risk_level=assessment.risk_level,
        should_notify=assessment.should_notify,
        predicted_departure=assessment.predicted_departure.isoformat()
        if assessment.predicted_departure
        else None,
        predicted_arrival=assessment.predicted_arrival.isoformat()
        if assessment.predicted_arrival
        else None,
        estimated_lateness_minutes=assessment.estimated_lateness_minutes,
        confidence=assessment.confidence,
        reason_codes=list(assessment.reason_codes),
        human_readable_reasons=list(assessment.human_readable_reasons),
        recommended_action=assessment.recommended_action,
        alternatives=[
            RouteAlternativeResponse(
                alternative_id=a.alternative_id,
                departure=a.departure.isoformat(),
                arrival=a.arrival.isoformat(),
                duration_seconds=a.duration_seconds,
                transfers=a.transfers,
                walking_distance_meters=a.walking_distance_meters,
                route_ids=list(a.route_ids),
                summary=a.summary,
            )
            for a in assessment.alternatives
        ],
        evidence_fingerprint=assessment.evidence_fingerprint,
        created_at=assessment.created_at.isoformat(),
    )


def create_app(container: AppContainer | None = None) -> FastAPI:
    container = container or build_container()
    configure_logging(container.settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await create_all(container.engine)  # type: ignore[arg-type]
        app.state.container = container
        yield
        await container.http.aclose()

    app = FastAPI(title="Commute Sentinel", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def get_container(request: Request) -> AppContainer:
        return request.app.state.container

    @app.exception_handler(CommuteSentinelError)
    async def handle_domain_error(request: Request, exc: CommuteSentinelError) -> JSONResponse:
        correlation_id = request.headers.get("x-correlation-id", str(utc_now().timestamp()))
        status = 404 if isinstance(exc, NotFoundError) else 400
        if isinstance(exc, AuthorizationError):
            status = 401
        body = ErrorEnvelope(
            error_code=exc.code,
            message=exc.message,
            correlation_id=correlation_id,
            validation_details=exc.details,
            retryable=exc.retryable,
        )
        return JSONResponse(status_code=status, content=body.model_dump())

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    async def ready(c: AppContainer = Depends(get_container)) -> JSONResponse:
        db_ok = True
        redis_ok = True
        try:
            from sqlalchemy import text

            async with c.session_factory() as session:  # type: ignore[operator]
                await session.execute(text("SELECT 1"))
        except Exception as exc:  # noqa: BLE001
            db_ok = False
            logger.warning("ready_db_failed", error=str(exc))
        status = 200 if db_ok else 503
        return JSONResponse(
            status_code=status,
            content={
                "status": "ready" if db_ok else "not_ready",
                "database": db_ok,
                "redis": redis_ok,
            },
        )

    @app.get("/metrics")
    async def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.post("/api/v1/profiles", response_model=ProfileResponse)
    async def create_profile(
        body: ProfileCreateRequest,
        c: AppContainer = Depends(get_container),
    ) -> ProfileResponse:
        profile = profile_from_create(body)
        created = await c.profiles.create(profile)
        return ProfileResponse.from_domain(created)

    @app.get("/api/v1/profiles", response_model=list[ProfileResponse])
    async def list_profiles(c: AppContainer = Depends(get_container)) -> list[ProfileResponse]:
        profiles = await c.profiles.list_profiles()
        return [ProfileResponse.from_domain(p) for p in profiles]

    @app.get("/api/v1/profiles/{profile_id}", response_model=ProfileResponse)
    async def get_profile(
        profile_id: UUID, c: AppContainer = Depends(get_container)
    ) -> ProfileResponse:
        profile = await c.profiles.get(profile_id)
        if profile is None:
            raise NotFoundError("Profile not found")
        return ProfileResponse.from_domain(profile)

    @app.patch("/api/v1/profiles/{profile_id}", response_model=ProfileResponse)
    async def patch_profile(
        profile_id: UUID,
        body: ProfileUpdateRequest,
        c: AppContainer = Depends(get_container),
    ) -> ProfileResponse:
        profile = await c.profiles.get(profile_id)
        if profile is None:
            raise NotFoundError("Profile not found")
        data = body.model_dump(exclude_unset=True)
        from dataclasses import replace

        from commute_sentinel.domain.models import ProfileSchedule

        schedule = profile.schedule
        if "days_of_week" in data or "normal_departure_time" in data:
            schedule = ProfileSchedule(
                days_of_week=tuple(data.get("days_of_week", list(schedule.days_of_week))),
                normal_departure_time=data.get(
                    "normal_departure_time", schedule.normal_departure_time
                ),
            )
        updates = {
            k: v for k, v in data.items() if k not in {"days_of_week", "normal_departure_time"}
        }
        # convert list fields
        for key in (
            "route_ids",
            "stop_ids",
            "agency_ids",
            "corridor_ids",
            "accessibility_requirements",
            "primary_travel_modes",
        ):
            if key in updates and updates[key] is not None:
                updates[key] = tuple(updates[key])
        updated = replace(profile, schedule=schedule, updated_at=utc_now(), **updates)
        saved = await c.profiles.update(updated)
        return ProfileResponse.from_domain(saved)

    @app.delete("/api/v1/profiles/{profile_id}")
    async def delete_profile(
        profile_id: UUID, c: AppContainer = Depends(get_container)
    ) -> dict[str, bool]:
        ok = await c.profiles.delete(profile_id)
        if not ok:
            raise NotFoundError("Profile not found")
        return {"deleted": True}

    @app.post("/api/v1/profiles/{profile_id}/evaluate", response_model=AssessmentResponse)
    async def evaluate_profile(
        profile_id: UUID,
        run_ingestion: bool = False,
        c: AppContainer = Depends(get_container),
    ) -> AssessmentResponse:
        assessment, _notification = await c.evaluation.evaluate_profile(
            profile_id,
            run_ingestion=run_ingestion,
        )
        return assessment_to_response(assessment)

    @app.get("/api/v1/profiles/{profile_id}/current-assessment", response_model=AssessmentResponse)
    async def current_assessment(
        profile_id: UUID, c: AppContainer = Depends(get_container)
    ) -> AssessmentResponse:
        assessment = await c.assessments.get_current(profile_id)
        if assessment is None:
            raise NotFoundError("No assessment found")
        return assessment_to_response(assessment)

    @app.get("/api/v1/profiles/{profile_id}/assessments", response_model=list[AssessmentResponse])
    async def list_assessments(
        profile_id: UUID, c: AppContainer = Depends(get_container)
    ) -> list[AssessmentResponse]:
        rows = await c.assessments.list_for_profile(profile_id)
        return [assessment_to_response(a) for a in rows]

    @app.get(
        "/api/v1/profiles/{profile_id}/notifications", response_model=list[NotificationResponse]
    )
    async def list_notifications(
        profile_id: UUID, c: AppContainer = Depends(get_container)
    ) -> list[NotificationResponse]:
        rows = await c.notifications.list_for_profile(profile_id)
        return [
            NotificationResponse(
                notification_id=n.notification_id,
                assessment_id=n.assessment_id,
                channel=n.channel,
                title=n.title,
                body=n.body,
                created_at=n.created_at.isoformat(),
            )
            for n in rows
        ]

    @app.get("/api/v1/sources/health", response_model=list[SourceHealthResponse])
    async def source_health(c: AppContainer = Depends(get_container)) -> list[SourceHealthResponse]:
        rows = await c.health.list_all()
        return [
            SourceHealthResponse(
                source=h.source.value,
                status=h.status,
                last_success_at=h.last_success_at.isoformat() if h.last_success_at else None,
                feed_age_seconds=h.feed_age_seconds,
                error_category=h.error_category,
                message=h.message,
            )
            for h in rows
        ]

    @app.post("/api/v1/ingestion/run")
    async def run_ingestion(
        c: AppContainer = Depends(get_container),
        x_admin_token: str | None = Header(default=None),
    ) -> dict[str, object]:
        if c.settings.is_production or not c.settings.enable_manual_ingestion:
            if not c.settings.admin_token or x_admin_token != c.settings.admin_token:
                raise AuthorizationError("Manual ingestion is protected")
        from commute_sentinel.domain.enums import SourceKey

        results = await c.ingestion.run_all(
            [
                SourceKey.SF511_TRIP_UPDATES,
                SourceKey.SF511_SERVICE_ALERTS,
                SourceKey.SF511_TRAFFIC,
                SourceKey.SF511_WZDX,
                SourceKey.NWS_FORECAST,
                SourceKey.NWS_ALERTS,
            ]
        )
        return {"results": results}

    return app


def run() -> None:
    import uvicorn

    from commute_sentinel.config import get_settings

    settings = get_settings()
    uvicorn.run(
        "commute_sentinel.interfaces.rest.main:create_app",
        factory=True,
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
    )


app = create_app
