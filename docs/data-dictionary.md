# Data dictionary

| Table | Purpose |
|-------|---------|
| users | Pilot user records |
| commute_profiles | Commute configuration |
| ingestion_runs | Source poll metadata |
| raw_source_payloads | Auditable raw payloads |
| canonical_events | Normalized events |
| commute_snapshots | Point-in-time commute state |
| commute_assessments | Risk outcomes |
| notifications | User-facing alerts |
| notification_deliveries | Delivery attempts |
| source_health | Per-source status |
| dead_letters | Invalid payloads |
| user_feedback | Notification feedback |

Timestamps are stored in UTC. Local display uses profile timezone at the boundary.
