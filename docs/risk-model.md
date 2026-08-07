# Risk model

Deterministic, configurable defaults (`RiskRuleConfig`):

| Rule | Points |
|------|--------|
| Relevant trip cancellation | min 95 |
| Delay exceeds arrival buffer | up to 40 |
| Transfer slack < 5 minutes | +25 |
| Relevant service alert | +20 |
| Relevant traffic incident | +15 |
| Relevant work zone | +10–15 |
| Severe weather alert | +10–15 |
| High precipitation probability | +5–10 |
| Primary feed stale/unavailable | reduce confidence; never treat as normal |

## Levels

| Score | Level |
|------:|-------|
| 0–24 | NORMAL |
| 25–49 | ELEVATED |
| 50–79 | HIGH |
| 80–100 | CRITICAL |

## Notify when

- score ≥ 50, or
- predicted arrival exceeds required arrival, or
- trip cancelled, or
- risk materially worsens / recommended action changes

Duplicate fingerprints within cooldown are suppressed.
