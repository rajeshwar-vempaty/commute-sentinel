from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from commute_sentinel.infrastructure.container import build_container
from commute_sentinel.infrastructure.persistence.db import create_all
from commute_sentinel.interfaces.rest.main import create_app


@pytest.fixture
async def client(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path}/test.db"
    container = build_container(
        database_url=db_url, synthetic_delay_seconds=720, use_memory_dedupe=True
    )
    await create_all(container.engine)  # type: ignore[arg-type]
    app = create_app(container)
    app.state.container = container
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac, container
    await container.http.aclose()


@pytest.mark.asyncio
async def test_health(client) -> None:
    ac, _ = client
    response = await ac.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_profile_crud_and_evaluate(client) -> None:
    ac, container = client
    payload = {
        "profile_name": "Bay Commute",
        "timezone": "America/Los_Angeles",
        "origin_lat": 37.792874,
        "origin_lon": -122.396942,
        "destination_lat": 37.599787,
        "destination_lon": -122.386667,
        "required_arrival_time": "09:00:00",
        "normal_departure_time": "08:05:00",
        "days_of_week": [0, 1, 2, 3, 4],
        "route_ids": ["BA:Yellow"],
        "stop_ids": ["BA:EMBR"],
        "agency_ids": ["BA"],
        "corridor_ids": ["US-101"],
        "arrival_buffer_minutes": 10,
        "fallback_preference": "Take Caltrain",
    }
    created = await ac.post("/api/v1/profiles", json=payload)
    assert created.status_code == 200, created.text
    profile_id = created.json()["profile_id"]

    # ingest synthetic 12-minute delay
    from commute_sentinel.domain.enums import SourceKey

    await container.ingestion.run_source(SourceKey.SYNTHETIC)

    evaluated = await ac.post(f"/api/v1/profiles/{profile_id}/evaluate")
    assert evaluated.status_code == 200, evaluated.text
    body = evaluated.json()
    assert body["risk_score"] >= 50
    assert "DELAY_EXCEEDS_BUFFER" in body["reason_codes"]

    current = await ac.get(f"/api/v1/profiles/{profile_id}/current-assessment")
    assert current.status_code == 200

    # second identical evaluation should not necessarily create another notification
    await ac.post(f"/api/v1/profiles/{profile_id}/evaluate")
    notes = await ac.get(f"/api/v1/profiles/{profile_id}/notifications")
    assert notes.status_code == 200
    assert len(notes.json()) >= 1
