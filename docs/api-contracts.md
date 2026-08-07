# API contracts

Versioned under `/api/v1`.

## Endpoints

| Method | Path | Notes |
|--------|------|-------|
| GET | `/health` | Liveness |
| GET | `/ready` | DB readiness |
| GET | `/metrics` | Prometheus |
| POST | `/api/v1/profiles` | Create |
| GET | `/api/v1/profiles` | List |
| GET | `/api/v1/profiles/{id}` | Get |
| PATCH | `/api/v1/profiles/{id}` | Update |
| DELETE | `/api/v1/profiles/{id}` | Delete |
| POST | `/api/v1/profiles/{id}/evaluate` | Evaluate |
| GET | `/api/v1/profiles/{id}/current-assessment` | Latest |
| GET | `/api/v1/profiles/{id}/assessments` | History |
| GET | `/api/v1/profiles/{id}/notifications` | Notifications |
| GET | `/api/v1/sources/health` | Source health |
| POST | `/api/v1/ingestion/run` | Protected in production |

## Error envelope

```json
{
  "error_code": "not_found",
  "message": "Profile not found",
  "correlation_id": "...",
  "validation_details": null,
  "retryable": false
}
```
