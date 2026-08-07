# Testing

```bash
uv run pytest -q
uv run pytest -m e2e -q
```

| Layer | Location |
|-------|----------|
| Unit | `tests/unit` |
| Contract | `tests/contract` |
| Integration | `tests/integration` |
| E2E | `tests/e2e` |

Live API tests are marked `@pytest.mark.live` and skipped unless secrets are present.

Critical e2e: 12-minute delay with 10-minute buffer → HIGH/CRITICAL, one notification, duplicate suppressed, worse delay re-notifies.
