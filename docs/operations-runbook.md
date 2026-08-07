# Operations runbook

## Health

- Liveness: `GET /health`
- Readiness: `GET /ready`
- Metrics: `GET /metrics`

## Common failures

| Symptom | Action |
|---------|--------|
| 511 auth failure | Check `API_511_KEY`; assessments continue with degraded confidence |
| 511 quota (60/h) | Reduce poll frequency; prefer regional `RG` feeds |
| NWS 403 | Fix `User-Agent` / contact email |
| OTP down | Stub planner used; primary risk assessment still works |
| Redis down | In-memory dedupe fallback (single process) |
| Duplicate alerts | Check fingerprint + cooldown |

## Proposed SLOs (pilot)

- 99% of evaluations complete < 5s (excluding live ingestion)
- Primary feed age p50 < 180s during monitoring windows
- Duplicate notification suppression > 90% for identical evidence

## Recovery

1. Restart worker (`commute-sentinel-worker`) — jobs re-register
2. Redis lock keys expire via TTL
3. Re-run `POST /api/v1/ingestion/run` with admin token if needed
