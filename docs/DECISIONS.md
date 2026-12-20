# Decisions

ADR-style log of decisions made during implementation.

- Per-deployment tiers (§9.4): tiers are deployment-level, not per-request.
- SQLite vs in-memory consumed store: in-memory default; SQLite for multi-instance.
- Fail-closed consume: handle consumed before GitHub call.
- Flag-only injection heuristics: S3 scanner is advisory, not a boundary.
- Tool names registered without `_tool` suffix for spec compliance.
- HTTP transport uses SDK's stateless_http mode with TransportSecuritySettings.
- The project identity is `patchfort` (distribution, import package, CLI, and GitHub repository); update the original brief's `gh-triage-mcp` placeholder accordingly.
- MCP SDK 2.4.0 is locked for current verification. Keep the `>=2.3,<3` range for v2-compatible installs and rerun checks after SDK updates.
- Use GitHub REST API version `2026-03-10` in PAT and GitHub App requests; this was current in the official API version documentation on 2026-12-20.
- GitHub Tasks support is an optional extension implemented locally. Its task records stay in process memory and are not durable or horizontally routable, so this extension is not suitable for multi-instance HTTP deployment.
- `pip-audit` found no known vulnerabilities among the installed dependencies on 2026-12-20. It could not match the local `patchfort==0.1.0` distribution to PyPI because the project is not published yet.
