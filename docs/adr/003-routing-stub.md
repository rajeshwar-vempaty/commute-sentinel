# ADR-003: Routing stub before OTP

## Decision

Expose `RoutePlanner` port with a deterministic stub; integrate OTP 2.9 GraphQL behind the same port when enabled.

## Reason

Bay Area graph build is heavy; MVP must not block on OTP.

## Consequences

Alternatives may be preference-based until OTP is up; assessments remain valid without routing.
