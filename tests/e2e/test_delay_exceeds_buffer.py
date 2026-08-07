from __future__ import annotations

import pytest

from commute_sentinel.application.dto import ProfileCreateRequest, profile_from_create
from commute_sentinel.domain.enums import SourceKey
from commute_sentinel.infrastructure.container import build_container
from commute_sentinel.infrastructure.persistence.db import create_all


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_delay_exceeds_buffer_e2e(tmp_path) -> None:
    db_url = f"sqlite+aiosqlite:///{tmp_path}/e2e.db"
    container = build_container(
        database_url=db_url, synthetic_delay_seconds=720, use_memory_dedupe=True
    )
    await create_all(container.engine)  # type: ignore[arg-type]

    request = ProfileCreateRequest(
        profile_name="E2E",
        origin_lat=37.79,
        origin_lon=-122.40,
        destination_lat=37.60,
        destination_lon=-122.39,
        required_arrival_time=__import__("datetime").time(9, 0),
        normal_departure_time=__import__("datetime").time(8, 5),
        route_ids=["BA:Yellow"],
        stop_ids=["BA:EMBR"],
        agency_ids=["BA"],
        arrival_buffer_minutes=10,
    )
    profile = profile_from_create(request)
    await container.profiles.create(profile)
    await container.ingestion.run_source(SourceKey.SYNTHETIC)

    assessment, notification = await container.evaluation.evaluate_profile(profile.profile_id)
    assert assessment.risk_score >= 50
    assert notification is not None

    assessment2, notification2 = await container.evaluation.evaluate_profile(profile.profile_id)
    assert notification2 is None
    assert assessment2.evidence_fingerprint == assessment.evidence_fingerprint

    # Material worsening
    container.ingestion._adapters[SourceKey.SYNTHETIC].delay_seconds = 1800  # type: ignore[attr-defined]
    await container.ingestion.run_source(SourceKey.SYNTHETIC)
    assessment3, notification3 = await container.evaluation.evaluate_profile(profile.profile_id)
    assert assessment3.risk_score >= assessment.risk_score
    assert notification3 is not None

    await container.http.aclose()
