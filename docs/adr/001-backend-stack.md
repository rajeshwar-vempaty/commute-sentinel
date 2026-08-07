# ADR-001: Backend stack

## Decision

Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL, Redis, APScheduler, httpx.

## Reason

Matches greenfield plan; async-friendly; strong typing; MCP SDK compatibility.

## Consequences

Single-language backend; Compose-based local ops; APScheduler is single-process and replaceable later.
