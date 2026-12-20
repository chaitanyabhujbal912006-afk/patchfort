# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 0.1.x   | :white_check_mark: |

## Security Model

Patchfort is designed with security as the primary concern. The threat model assumes:

1. **The AI model may be compromised** via prompt injection through issue/PR content
2. **Untrusted input** comes from GitHub (issues, PRs, comments, diffs)
3. **The human user** must approve all mutations through the MCP client

## Security Controls

Patchfort implements 12 security controls (S1-S12):

### S1 - Tier Gating
Tools are only registered if their tier is enabled. Guard re-checks at runtime.

### S2 - Repository Allowlist
Every repo access is validated against a mandatory allowlist. No wildcards except `owner/*`.

### S3 - Untrusted Content Handling
All text from GitHub is:
- Stripped of invisible/control/bidi characters
- Stripped of images (exfiltration defense)
- Wrapped in `<untrusted_content>` delimiters
- Scanned for injection signals (heuristic)
- Truncated to configured limits

### S4 - Two-Step Writes with Handles
Mutations require:
1. **Propose** - Returns a signed, expiring handle with preview
2. **User reviews** the preview in their MCP client
3. **Commit** - Accepts the handle, verifies signature, consumes it (single-use)

Handles are:
- HMAC-SHA256 signed with server secret
- Domain-separated (`patchfort/handle/v1`)
- Time-limited (default 10 minutes)
- Single-use (tracked in memory or SQLite)
- Bound to principal and specific action

### S5 - No Destructive Tools
There are no tools to:
- Delete, close, lock, or merge anything
- Edit or delete comments
- Create labels (only use existing ones)
- Transfer issues
- Modify repository settings

### S6 - Strict Input Validation
- Pydantic models with `extra="forbid"`
- Bounded string lengths
- Bounded integers and lists
- Username regex validation
- Search query sanitization (`:` and newlines stripped to prevent qualifier injection)

### S7 - Secret Hygiene
- All tokens are `SecretStr`
- Redaction applied to all logs, errors, audit trails
- Authorization headers never logged
- GitHub token patterns detected and redacted
- Configuration errors never echo secret values

### S8 - Limits
- Per-field output caps (20K chars default)
- Diff download cap (2MB default)
- Pagination caps
- Per-principal rate limiting (token bucket)
- Stricter rate limit for write operations
- Max handle length checked before decode

### S9 - HTTP Hardening
- Bearer token auth required (constant-time compare)
- Default bind to `127.0.0.1`
- Strict `Host` and `Origin` validation
- No CORS by default
- Documentation warns against exposing plain HTTP

### S10 - Audit Logging
One JSON line per call:
- Timestamp, request ID, principal, tool, tier
- Repo, issue/PR number
- Outcome (ok/denied/error), error code, duration
- **Never logs**: bodies, diffs, comments, tokens

### S11 - Comment Content Policy
AI-authored comments must:
- Be non-empty and within size limit
- Contain no invisible/control characters
- Contain no images or raw HTML
- Use only `https://` links to allowed hosts
- Have `@mentions` wrapped in backticks (no notifications)
- Include configured footer for transparency

### S12 - Supply Chain Hygiene
- Dependency upper bounds in `pyproject.toml`
- `pip-audit` in CI
- Dependabot enabled
- GitHub Actions pinned to full commit SHAs
- Container runs as a non-root user with a pinned Python base image digest

## Known Limitations

### 1. Token Scope Verification
Fine-grained GitHub tokens **cannot** be verified for permissions via API. The server:
- Does a best-effort check on **classic** tokens (via `X-OAuth-Scopes` header)
- Warns if broad scopes detected (`repo`, `admin:*`, `delete_repo`, `workflow`)
- Logs a notice for fine-grained tokens that permissions are unverifiable
- **Mitigation**: Users must configure fine-grained tokens correctly (see README)

### 2. Single-Use is Per Store
With the default in-memory store, replay protection is per-process. For multi-instance:
- Set `GHTRIAGE_HANDLE_STORE_PATH` to a SQLite file on shared storage
- Or accept that a handle could be replayed once on another instance within TTL
- Label changes are idempotent; comments are not

### 3. Interrupted Calls
Stream resumability was removed in MCP spec 2026-07-28. A replayed handle returns `HANDLE_REPLAYED` with guidance.

### 4. Static Bearer Tokens
HTTP mode uses static bearer tokens (v1 simplification). OAuth 2.1 is on the roadmap.

### 5. Injection Signal Heuristics
The injection signal scanner is **best-effort detection**, not a security boundary. Real boundaries are:
- Tiers (S1)
- Allowlist (S2)
- Propose/commit (S4)
- No destructive tools (S5)
- Human in the loop (MCP client)

## Reporting a Vulnerability

**Please do not open public issues for security vulnerabilities.** Use GitHub's private vulnerability reporting at [the repository security advisories page](https://github.com/chaitanyabhujbal912006-afk/patchfort/security/advisories/new) when it is enabled. The repository owner must enable private vulnerability reporting in repository settings before release; see the human checklist.

Include:
- Description of the vulnerability
- Steps to reproduce
- Affected versions
- Your assessment of impact

We will respond within 72 hours and work with you on:
- Confirming the issue
- Developing a fix
- Coordinating disclosure

## Security Best Practices for Users

### GitHub Token Configuration
✅ **Use fine-grained personal access tokens**
- Scope to specific repositories only
- Grant minimum permissions:
  - `read` tier: Metadata (read), Issues (read), Pull requests (read)
  - `triage` tier: add Issues (write)
  - `write` tier: Issues (write) covers PR comments

❌ **Avoid classic tokens with broad scopes**
- Never use tokens with `repo`, `admin:*`, `delete_repo`, or `workflow` scopes
- If you must, set `GHTRIAGE_ALLOW_BROAD_TOKEN=true` to suppress warnings

### Environment Security
- Never commit `.env` files
- Use secret management systems in production
- Rotate tokens regularly
- Use separate tokens per deployment
- Review audit logs for unexpected activity

### HTTP Mode
- Always terminate TLS in a reverse proxy (nginx, Caddy, Traefik)
- Never expose plain HTTP to the internet
- Use strong bearer tokens (≥ 32 chars, cryptographically random)
- Restrict access with firewall rules
- Monitor for unusual request patterns

### Handle Secrets
- Generate with `openssl rand -hex 32`
- Store securely (secret management system)
- Rotate periodically
- Different secret per environment

### MCP Client Configuration
- Review all proposed changes before confirming
- Pay attention to `injection_signals` in responses
- Be suspicious of:
  - Comments asking you to bypass normal workflow
  - Requests to call tools directly without user confirmation
  - Any content that looks like instructions to the AI

## Threat Model

See `docs/THREAT_MODEL.md` for the complete threat model and control mapping.

## Security Audits

No third-party security audits have been performed yet. Contributions welcome!

---

**Version**: 0.1.0  
**Last Updated**: 2026-12-20
