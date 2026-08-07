# ADR-002: MCP SDK v2 MCPServer

## Decision

Use official `mcp>=2,<3` with `MCPServer` (not v1 `FastMCP`).

## Reason

Verified against August 2026 official docs; FastMCP renamed in v2.

## Consequences

Pin major version; stdio for local Inspector; tools delegate to application services.
