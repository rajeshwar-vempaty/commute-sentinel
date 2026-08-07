# Commute Sentinel

Personalized, continuously running commute-risk monitoring for the San Francisco Bay Area.

> Given that you must arrive by a specific time, is your planned commute currently at risk, and what should you do?

## Architecture

Clean architecture: domain ← application ← infrastructure/interfaces.

Runtime processes: API (FastAPI), worker (APScheduler), optional MCP server, PostgreSQL, Redis, optional OpenTripPlanner, optional React UI.

See [docs/architecture.md](docs/architecture.md) and [docs/data-sources.md](docs/data-sources.md).

## Prerequisites

- Python 3.12+
- [uv](https://github.com/astral-sh/uv)
- Docker Compose (recommended for Postgres/Redis)
- Optional: Node 22+ for the web UI
- Optional: 511 SF Bay API key for live transit/traffic feeds

## Quick start

```bash
cp .env.example .env
# set API_511_KEY and NWS_CONTACT_EMAIL when available

uv sync --extra dev
docker compose up -d postgres redis
uv run alembic upgrade head
uv run uvicorn commute_sentinel.interfaces.rest.main:create_app --factory --host 0.0.0.0 --port 8000
```

In another terminal:

```bash
uv run commute-sentinel-worker
uv run python scripts/seed_example_profile.py
```

### Tests

```bash
uv run pytest -q
uv run ruff check src tests
```

Tests use SQLite and do not require Docker or live APIs.

### MCP

```bash
uv run commute-sentinel-mcp
# or: uv run mcp dev src/commute_sentinel/interfaces/mcp/server.py
```

See [docs/mcp.md](docs/mcp.md).

### Example API calls

```bash
curl -s localhost:8000/health
curl -s -X POST localhost:8000/api/v1/profiles -H 'content-type: application/json' -d @- <<'JSON'
{
  "profile_name": "Demo",
  "origin_lat": 37.792874,
  "origin_lon": -122.396942,
  "destination_lat": 37.599787,
  "destination_lon": -122.386667,
  "required_arrival_time": "09:00:00",
  "normal_departure_time": "08:05:00",
  "route_ids": ["BA:Yellow"],
  "stop_ids": ["BA:EMBR"],
  "agency_ids": ["BA"],
  "arrival_buffer_minutes": 10
}
JSON
```

## Known limitations

- MVP targets one user / one commute / Bay Area.
- Without `API_511_KEY`, 511 adapters return empty feeds; use the synthetic source for demos/tests.
- OpenTripPlanner is optional (`OTP_ENABLED=false` by default); a deterministic stub provides alternatives.
- No multi-user auth until Phase 16 hardening controls are enabled for production.

## Data-source disclaimers

Transit and traffic data © 511 SF Bay / MTC. Weather data from the National Weather Service. This project is not affiliated with those agencies. Always verify critical travel decisions with official sources.
