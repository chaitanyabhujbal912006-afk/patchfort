# Changelog

All notable changes to `patchfort` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- Updated the locked MCP Python SDK to 2.4.0 and refreshed the verified SDK/API facts.
- Updated GitHub REST requests to API version `2026-03-10` and pinned release actions and the container base image.
- Made `make check` run formatting, typing, and the 90% coverage-gated suite.

### Fixed
- Corrected GitHub App JWT issuer encoding and API version headers.
- Corrected Tasks extension timestamp, TTL unit, task lookup, and result response handling; added lifecycle tests.

## [0.1.0] - 2026-12-11

### Added
- **Security Core**:
  - Deployment-level capability tiers (`read`, `triage`, `write`) with tool-registration gating (`S1`) and single-chokepoint `Guard.run` enforcement.
  - Repository allowlist (`owner/repo`, `owner/*`) rejecting path traversal and URL smuggling (`S2`).
  - Untrusted content sanitizer stripping invisible/control characters and images, neutralizing delimiter breakouts, detecting heuristic injection signals, and wrapping outputs in `<untrusted_content>` (`S3`).
  - HMAC-SHA256 signed, expiring, principal-bound, single-use handles for two-step propose → confirm → commit mutations (`S4`), backed by in-memory or SQLite consumed-handle stores.
  - Strict Pydantic input validation (`extra="forbid"`), search qualifier sanitization (`S6`), secret redaction (`S7`), per-principal rate limiting and byte/char caps (`S8`), structured JSONL audit logging (`S10`), and AI-comment policy checks (`S11`).
- **GitHub REST Client & MCP Server**:
  - Async `GitHubClient` with retry on transient GET 502/503/504 errors, streaming PR diff byte caps, and startup token validation.
  - 11 MCP tools across `read` (`get_policy`, `list_labels`, `search_issues`, `get_issue`, `get_pull_request`, `list_pr_files`, `get_pr_diff`), `triage` (`propose_labels`, `apply_labels`), and `write` (`propose_comment`, `post_comment`).
  - Stateless `stdio` and Streamable HTTP (`MCP-Protocol-Version: 2026-07-28`) transports with constant-time bearer auth, SHA-256 principal derivation, Host/Origin DNS-rebinding checks (`S9`), and `/healthz`.
  - CLI `--version` and `--check-config` flags.
- **Packaging, CI, and Docs**:
  - CI and release workflows, Dependabot config, non-root `Dockerfile`, `Makefile`, `SECURITY.md`, `docs/ARCHITECTURE.md`, `docs/THREAT_MODEL.md`, `docs/DECISIONS.md`, `docs/SMOKE_TEST.md`, and `docs/TODO_HUMAN.md`.
