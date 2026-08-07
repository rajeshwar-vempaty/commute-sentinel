# MCP

## Server

Official MCP Python SDK v2 (`mcp>=2,<3`) using `MCPServer`.

```bash
uv run commute-sentinel-mcp
```

Inspector:

```bash
uv run mcp dev src/commute_sentinel/interfaces/mcp/server.py
```

## Tools

| Tool | Purpose |
|------|---------|
| `evaluate_commute` | Run deterministic evaluation for a profile ID |
| `get_current_commute_risk` | Latest risk summary |
| `get_commute_assessment` | Full assessment by ID |
| `list_route_alternatives` | Alternatives from current assessment |
| `get_source_health` | Source health rows |

## Resources

- `commute://profiles/{profile_id}`
- `commute://assessments/{assessment_id}`
- `commute://sources/health`

Tools call the same application services as the REST API.
