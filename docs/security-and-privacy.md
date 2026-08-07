# Security and privacy

- Secrets via environment only; never commit `.env`
- Exact coordinates are sensitive — avoid logging lat/lon
- Redact API keys from exception traces
- Manual ingestion protected when `APP_ENV=production`
- Webhook URLs must be http(s)
- Retention defaults: raw 7d, events 30d, assessments 180d
- AuthN/Z required before multi-user release
- LLM prompts must not include secrets; validate outputs against evidence
