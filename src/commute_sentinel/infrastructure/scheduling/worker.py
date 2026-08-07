from __future__ import annotations

import asyncio

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from commute_sentinel.config import get_settings
from commute_sentinel.domain.enums import SourceKey
from commute_sentinel.infrastructure.cache.redis_store import RedisDedupeStore
from commute_sentinel.infrastructure.container import build_container
from commute_sentinel.infrastructure.persistence.db import create_all
from commute_sentinel.observability.logging import configure_logging, get_logger

logger = get_logger(__name__)


async def _locked(lock_store: RedisDedupeStore, name: str, ttl: int, coro):  # type: ignore[no-untyped-def]
    acquired = await lock_store.acquire_lock(f"joblock:{name}", ttl_seconds=ttl)
    if not acquired:
        logger.info("job_skipped_overlap", job=name)
        return
    await coro


async def async_main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    container = build_container(settings)
    await create_all(container.engine)  # type: ignore[arg-type]
    locks = RedisDedupeStore(settings.redis_url)
    scheduler = AsyncIOScheduler()

    async def poll_trip_updates() -> None:
        await _locked(
            locks,
            "trip_updates",
            55,
            container.ingestion.run_source(
                SourceKey.SF511_TRIP_UPDATES, agency_ids=settings.agency_list
            ),
        )

    async def poll_alerts() -> None:
        await _locked(
            locks,
            "service_alerts",
            110,
            container.ingestion.run_source(
                SourceKey.SF511_SERVICE_ALERTS, agency_ids=settings.agency_list
            ),
        )

    async def poll_traffic() -> None:
        await _locked(
            locks, "traffic", 170, container.ingestion.run_source(SourceKey.SF511_TRAFFIC)
        )

    async def poll_wzdx() -> None:
        await _locked(locks, "wzdx", 290, container.ingestion.run_source(SourceKey.SF511_WZDX))

    async def poll_weather() -> None:
        profiles = await container.profiles.get_active_profiles()
        if not profiles:
            return

        async def _run() -> None:
            p = profiles[0]
            await container.ingestion.run_source(
                SourceKey.NWS_FORECAST,
                latitude=p.origin_lat,
                longitude=p.origin_lon,
            )
            await container.ingestion.run_source(
                SourceKey.NWS_ALERTS,
                latitude=p.origin_lat,
                longitude=p.origin_lon,
            )

        await _locked(locks, "weather", 290, _run())

    async def evaluate_profiles() -> None:
        async def _run() -> None:
            profiles = await container.profiles.get_active_profiles()
            for profile in profiles:
                await container.evaluation.evaluate_profile(profile.profile_id, run_ingestion=False)

        await _locked(locks, "evaluate", 55, _run())

    async def retention_purge() -> None:
        from commute_sentinel.infrastructure.persistence.retention import purge_expired

        async def _run() -> None:
            await purge_expired(
                container.session_factory,  # type: ignore[arg-type]
                raw_days=settings.raw_payload_retention_days,
                event_days=settings.canonical_event_retention_days,
                assessment_days=settings.assessment_retention_days,
            )

        await _locked(locks, "retention", 3500, _run())

    # Respect 511 60/hour shared quota: sparse polling
    scheduler.add_job(
        poll_trip_updates, "interval", seconds=120, id="trip_updates", max_instances=1
    )
    scheduler.add_job(poll_alerts, "interval", seconds=300, id="service_alerts", max_instances=1)
    scheduler.add_job(poll_traffic, "interval", seconds=300, id="traffic", max_instances=1)
    scheduler.add_job(poll_wzdx, "interval", seconds=600, id="wzdx", max_instances=1)
    scheduler.add_job(poll_weather, "interval", seconds=600, id="weather", max_instances=1)
    scheduler.add_job(evaluate_profiles, "interval", seconds=120, id="evaluate", max_instances=1)
    scheduler.add_job(retention_purge, "interval", hours=24, id="retention", max_instances=1)

    scheduler.start()
    logger.info("worker_started")
    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        scheduler.shutdown(wait=False)
        await container.http.aclose()


def run() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    run()
