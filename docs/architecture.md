# Architecture

## Primary question

> Given that the user must arrive by a specific time, is the planned commute currently at risk, and what action should they take?

## Runtime processes

- **api** — FastAPI REST (`/health`, `/ready`, `/metrics`, `/api/v1/*`)
- **worker** — APScheduler jobs for ingestion and evaluation
- **mcp_server** — Official MCP SDK v2 `MCPServer` (stdio)
- **postgres** — durable state
- **redis** — cache, dedupe, job locks, current source state
- **otp** (optional) — OpenTripPlanner 2.9 GraphQL
- **web** (optional) — React/Vite UI

## Clean architecture

```
domain  <-  application  <-  infrastructure + interfaces
```

Domain has no imports of FastAPI, SQLAlchemy, Redis, httpx, or MCP.

## Logical data flow

```
Scheduler
  -> SourceAdapter
  -> Raw validation
  -> Normalization
  -> Canonical event persistence
  -> Current-state update (Redis)
  -> Profile relevance matching
  -> Snapshot construction
  -> Deterministic risk assessment
  -> Route alternatives when required
  -> Optional LLM explanation (validated)
  -> Notification decision
  -> Delivery adapter
  -> Delivery persistence
```

## Trust boundaries

- External APIs are untrusted; schema-validate and freshness-check everything.
- LLM output is untrusted; validate against structured evidence.
- Secrets live only in environment variables.
- Exact coordinates are sensitive; minimize logging and retention.
