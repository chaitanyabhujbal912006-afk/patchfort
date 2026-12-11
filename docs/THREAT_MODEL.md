# Threat Model

`patchfort` assumes issue titles, bodies, comments, and PR diffs are untrusted third-party inputs that may attempt prompt injection against the connected AI assistant.

## Threat-to-Control Matrix (T1–T10)

| ID | Threat | Primary Controls | Residual Risk | Named Verification Tests |
|----|--------|------------------|---------------|--------------------------|
| **T1** | Prompt injection in issue/PR text hijacks the model into mutating a repo | `S1` (read-only default), `S3` (sanitize + `<untrusted_content>` + signals), `S4` (propose → confirm → commit handles) | Model could still be tricked into calling `propose_*` if enabled; human confirmation in the MCP client remains required | `test_S3_injection_corpus_signals_and_breakout`, `test_S1_tier_gating_blocks_disabled_tools` |
| **T2** | Malicious content breaks out of `<untrusted_content>` delimiters | `S3` (`_BREAKOUT` escapes `<\s*/?\s*untrusted_content` before wrapping) | Downstream client rendering bugs outside XML-tag escaping | `test_S3_injection_corpus_signals_and_breakout` |
| **T3** | Hidden Unicode / bidi overrides / Markdown or HTML image exfiltration | `S3` (strips invisible & control chars, strips Markdown/HTML images) | Non-image URLs in issue bodies remain readable text | `test_S3_injection_corpus_signals_and_breakout` |
| **T4** | Model fabricates, replays, or steals a mutation handle | `S4` (HMAC-SHA256 `ghm1.` handles, TTL, `jti` single-use consume, principal binding) | With in-memory store, replay protection is per-process; use SQLite (`GHTRIAGE_HANDLE_STORE_PATH`) for multi-instance | `test_forged_handle_rejected`, `test_handle_replay_single_mutation`, `test_S4_cross_instance_and_cross_principal_handles` |
| **T5** | Cross-repository access or search qualifier smuggling (`repo:other/x`) | `S2` (strict allowlist + traversal checks + re-check on handle commit), `S6` (colon/newline stripping in `build_search_query`) | Overly broad `owner/*` patterns if configured by operator | `test_S2_allowlist_and_query_smuggling_blocked`, `test_repo_escape_in_handle_rejected` |
| **T6** | Destructive repository actions (delete, close, merge, label creation) | `S5` (no destructive tools implemented or registered) | None within `patchfort` tool surface | `test_S5_no_destructive_tools_registered` |
| **T7** | Token leakage in tool errors, stdout, stderr, or audit logs | `S7` (`SecretStr`, pattern redaction, sanitized HTTP errors), `S10` (content/secret-free audit JSONL) | Operator misconfiguration logging raw env vars outside the process | `test_S7_secret_canary_never_leaked`, `test_S10_audit_log_omits_content_and_secrets` |
| **T8** | DoS via giant diffs, oversized payloads, or tool-call floods | `S8` (2 MB streaming diff cap, char caps, max handle length, per-principal token buckets) | Single-process rate limits unless fronted by reverse-proxy limits | `test_S8_sanitize_1mb_under_1s` |
| **T9** | Remote HTTP hijacking, unauthenticated calls, or DNS rebinding | `S9` (required constant-time bearer auth, loopback bind default, Host/Origin checks, no CORS) | Static bearer tokens in v1; always terminate TLS in a reverse proxy | `test_S9_healthz_and_bearer_auth`, `test_S9_foreign_origin_and_bad_host_rejected` |
| **T10** | Comment spam, notification pings (`@mention`), HTML/image injection in AI replies | `S11` (rejects HTML/images/invisible chars/`http://`/unlisted hosts, wraps `@mentions` in backticks, appends footer) | Operator adding untrusted domains to `GHTRIAGE_COMMENT_LINK_HOSTS` | `test_S11_comment_policy_rejects_abuse_and_wraps_mentions` |

## Supply Chain & Operational Hygiene (`S12`)

- Core dependencies in `pyproject.toml` carry upper bounds (`test_S12_dependencies_have_upper_bounds`).
- `pip-audit` runs in CI (`.github/workflows/ci.yml`), Dependabot is configured (`.github/dependabot.yml`), and the `Dockerfile` runs as non-root user `patchfort` with `/data` volume support.
- See [SECURITY.md](../SECURITY.md) for limitations and disclosure policy.
