# Deployment

MVP deployment target is Docker Compose (not Kubernetes).

```bash
cp .env.example .env
# set secrets
docker compose up -d --build
```

Optional profiles:

- `--profile web` for nginx-hosted UI
- `--profile otp` for OpenTripPlanner (requires graph data under `docker/otp/data`)

## Production checklist

- Set `APP_ENV=production`
- Set `ADMIN_TOKEN` and disable open manual ingestion
- Provide `API_511_KEY`, `NWS_CONTACT_EMAIL`
- Configure backups for Postgres
- Enable retention jobs in the worker (see operations runbook)
