# Local development

1. Copy `.env.example` → `.env`
2. `uv sync --extra dev`
3. Start Postgres/Redis: `docker compose up -d postgres redis` (if Docker available)
4. Without Docker, unit/integration tests use SQLite automatically
5. `uv run alembic upgrade head` (Postgres URL from `.env`)
6. API: `uv run uvicorn commute_sentinel.interfaces.rest.main:create_app --factory --port 8000`
7. Worker: `uv run commute-sentinel-worker`
8. Web: `cd apps/web && npm install && npm run dev`

## SQLite-only smoke

```bash
DATABASE_URL=sqlite+aiosqlite:///./local.db uv run pytest -q
```
