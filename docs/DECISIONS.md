# Decisions

ADR-style log of decisions made during implementation.

- Per-deployment tiers (§9.4): tiers are deployment-level, not per-request.
- SQLite vs in-memory consumed store: in-memory default; SQLite for multi-instance.
- Fail-closed consume: handle consumed before GitHub call.
- Flag-only injection heuristics: S3 scanner is advisory, not a boundary.
- Tool names registered without `_tool` suffix for spec compliance.
- HTTP transport uses SDK's stateless_http mode with TransportSecuritySettings.
- mcp SDK version string not available; reported as "unknown".