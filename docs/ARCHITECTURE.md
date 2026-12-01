# Architecture Overview

## System Architecture

Patchfort is a stateless MCP server that provides safe GitHub issue and PR triage capabilities to AI assistants.

### High-Level Components

```
┌─────────────────────────────────────────────────────────────┐
│                    MCP Client (Claude, etc.)                  │
└─────────────────────────┬───────────────────────────────────┘
                          │ MCP Protocol (stdio or HTTP)
┌─────────────────────────▼───────────────────────────────────┐
│                    patchfort MCP Server                       │
│  ┌───────────────────────────────────────────────────────┐  │
│  │              MCPServer (mcp.server.mcpserver)         │  │
│  │  • Tool registration (conditional by tier)            │  │
│  │  • Request routing                                     │  │
│  │  • Instructions for model                              │  │
│  └─────────────────────────┬─────────────────────────────┘  │
│                            │                                │
│  ┌─────────────────────────▼─────────────────────────────┐  │
│  │                  Tool Functions                        │  │
│  │  • read.py: get_policy, list_labels, search_issues    │  │
│  │  • triage.py: propose_labels, apply_labels            │  │
│  │  • write.py: propose_comment, post_comment            │  │
│  └─────────────────────────┬─────────────────────────────┘  │
│                            │                                │
│  ┌─────────────────────────▼─────────────────────────────┐  │
│  │                   Guard (Choke Point)                  │  │
│  │  1. Tier check (S1)                                    │  │
│  │  2. Rate limit (S8)                                    │  │
│  │  3. Repo allowlist (S2)                                │  │
│  │  4. Execute function                                   │  │
│  │  5. Audit log (S10)                                    │  │
│  └─────────────────────────┬─────────────────────────────┘  │
│                            │                                │
│  ┌─────────────────────────▼─────────────────────────────┐  │
│  │                  Supporting Services                    │  │
│  │  • GitHubClient: Async REST API client                │  │
│  │  • HandleCodec: HMAC-signed handles                   │  │
│  │  • ConsumedStore: Single-use tracking                 │  │
│  │  • RepoPolicy: Allowlist validation                   │  │
│  │  • RateLimiter: Token bucket per principal           │  │
│  │  • AuditLogger: JSONL structured logging              │  │
│  └─────────────────────────┬─────────────────────────────┘  │
│                            │                                │
└────────────────────────────┼────────────────────────────────┘
                             │ HTTPS
┌────────────────────────────▼────────────────────────────────┐
│                    GitHub REST API                          │
└─────────────────────────────────────────────────────────────┘
```

### Core Design Principles

#### 1. Security First
- All text from GitHub is untrusted
- Every tool call passes through Guard.run
- No destructive operations exist
- Two-step mutations with human confirmation

#### 2. Stateless Architecture
- No per-client state
- No sessions (MCP spec 2026-07-28)
- Cross-call continuity via signed handles only
- Any instance can serve any request

#### 3. Tiered Capabilities
- **read**: Always enabled, safe operations
- **triage**: Requires handle secret, label management
- **write**: Requires handle secret, comment posting
- Tools of disabled tiers are not even registered

#### 4. Defense in Depth
- Tier check at registration (S1)
- Tier check at runtime (Guard)
- Repo allowlist before any network call
- Handle verification before mutation
- Audit logging of all operations

### Module Responsibilities

#### SDK-Independent Core (src/patchfort/*.py)
These modules can be tested without importing the MCP SDK:

- **errors.py**: Typed exception hierarchy with stable codes
- **config.py**: Settings loading and validation
- **allowlist.py**: Repository validation and allowlist checking
- **sanitize.py**: Untrusted content cleaning and injection detection
- **comment_policy.py**: AI comment validation
- **handles.py**: HMAC-signed handle minting and verification
- **ratelimit.py**: Token bucket rate limiting
- **redact.py**: Secret redaction
- **audit.py**: Structured JSONL logging
- **guard.py**: Security choke point
- **github.py**: Async GitHub REST client
- **models.py**: Pydantic input/output models

#### MCP Wiring (src/patchfort/server.py, tools/*.py)
Thin layer on top of core:

- **server.py**: Builds MCPServer, registers tools by tier
- **tools/read.py**: Read-tier tool implementations
- **tools/triage.py**: Triage-tier tool implementations
- **tools/write.py**: Write-tier tool implementations

### Data Flow

#### Read Operation (e.g., get_issue)
1. MCP client calls tool with parameters
2. Tool function validates input with Pydantic
3. Guard.run checks tier, rate limit, repo allowlist
4. GitHubClient fetches data from GitHub API
5. Response is sanitized (clean, wrap, detect signals)
6. Audit log entry written
7. Result returned to client

#### Write Operation (e.g., apply_labels)
1. **Propose phase**: `propose_labels` validates, mints handle, returns preview
2. Human reviews preview in MCP client
3. **Commit phase**: `apply_labels` receives handle
4. Guard.run checks tier, rate limit (no repo yet)
5. Handle verified (signature, expiry, principal, kind)
6. Repo allowlist re-checked from handle payload
7. Handle consumed (single-use)
8. GitHub API call made
9. Audit log entry written
10. Result returned to client

### Security Boundaries

#### Input Boundaries
- All tool inputs validated via Pydantic (extra="forbid")
- Repository strings normalized and allowlisted
- Search queries sanitized to prevent qualifier injection
- Comment bodies validated against policy

#### Output Boundaries
- All GitHub text sanitized and wrapped in delimiters
- Images removed (exfiltration defense)
- Injection signals detected and reported
- Secrets redacted from all outputs and logs
- Size limits enforced

#### Trust Boundaries
- **Trusted**: Server configuration, handle secrets
- **Semi-trusted**: AI model (can be manipulated)
- **Untrusted**: All GitHub content (issues, PRs, comments, diffs)
- **Untrusted**: User input (validated but not trusted)

### Stateless Compliance

#### No Session State
- No `Mcp-Session-Id` header used
- No per-connection state in memory
- No server→client requests

#### Cross-Call State
- Only via signed handles (propose→commit)
- Handles are self-contained (no server lookup needed)
- Single-use tracking in memory or SQLite (optional)

#### Identical Tool Lists
- Same tools for all clients of a deployment
- Tier configuration is deployment-level

### Scalability

#### Horizontal Scaling
- Stateless design allows multiple instances
- Shared SQLite file for handle store (multi-instance)
- Rate limiting is per-process (documented limitation)

#### Vertical Scaling
- Async I/O throughout (httpx.AsyncClient)
- Streaming for large diffs
- Connection pooling via httpx

### Error Handling

#### Error Hierarchy
All errors inherit from `GhTriageError` with stable codes:
- `VALIDATION_ERROR` - Invalid input
- `REPO_NOT_ALLOWED` - Repository not in allowlist
- `TIER_DISABLED` - Capability not enabled
- `UNAUTHORIZED` - Auth failed
- `NOT_FOUND` - Resource not found/visible
- `RATE_LIMITED` - Rate limit exceeded
- `UPSTREAM_ERROR` - GitHub API error
- `INVALID_HANDLE` - Handle invalid/tampered
- `HANDLE_EXPIRED` - Handle expired
- `HANDLE_REPLAYED` - Handle already used
- `INTERNAL` - Unexpected error

#### Error Safety
- Never include stack traces
- Never include tokens or secrets
- Never include raw upstream bodies
- Generic messages for unexpected errors
- Detailed redacted logs to stderr

### Testing Strategy

#### Offline Testing
- No real GitHub API calls
- Mock with respx
- Fixtures for recorded response shapes

#### Test Layers
1. **Unit tests**: SDK-independent modules
2. **Tool tests**: Tool functions with mocked dependencies
3. **Protocol tests**: End-to-end through MCPServer

#### Security Testing
- Injection corpus for signal detection
- Handle tampering attempts
- Rate limit enforcement
- Secret redaction verification
- Delimiter breakout prevention
