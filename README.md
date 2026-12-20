# patchfort

A safe, scoped, stateless MCP server for GitHub issue and pull-request triage.

## Overview

**patchfort** is an MCP (Model Context Protocol) server that enables AI assistants like Claude to safely triage GitHub issues and review pull requests with comprehensive security controls.

### Key Features

- 🔒 **Security-first design** - Assumes the AI model may be compromised via prompt injection
- 🎯 **Capability tiers** - Granular control: `read` < `triage` < `write`
- 🛡️ **Two-step mutations** - Propose → review → commit workflow with signed handles
- 📋 **Repository allowlist** - Strict control over which repos can be accessed
- 🔍 **Untrusted content handling** - All third-party text is sanitized and wrapped
- 📊 **Audit logging** - Complete accountability trail of all operations
- 🚫 **No destructive actions** - Cannot delete, close, or merge anything
- ⚡ **Stateless architecture** - Follows MCP spec revision 2026-07-28

## Status

**Release preparation:** 266 offline tests pass with 90.26% coverage in the local Python 3.14.6 environment. Targets MCP spec `2026-07-28` and is verified against the official MCP Python SDK 2.4.0 (dependency range `mcp>=2.3,<3`). Live GitHub smoke testing and container builds remain for a maintainer to complete.

## Installation

```bash
# Install via uv (recommended)
uv pip install patchfort

# Or via pip
pip install patchfort
```

## Quick Start

### Configuration

Set environment variables or create a `.env` file:

```bash
# Required
GHTRIAGE_GITHUB_TOKEN=your_github_token_here
GHTRIAGE_ALLOWED_REPOS=owner/repo1,owner/repo2

# Optional - enable triage/write capabilities
GHTRIAGE_TIERS=read,triage,write
GHTRIAGE_HANDLE_SECRET=$(openssl rand -hex 32)

# HTTP transport (optional)
GHTRIAGE_TRANSPORT=http
GHTRIAGE_HTTP_HOST=127.0.0.1
GHTRIAGE_HTTP_PORT=8080
GHTRIAGE_HTTP_BEARER_TOKENS=your_secret_token_1,your_secret_token_2
GHTRIAGE_ALLOWED_ORIGINS=https://example.com
```

### Running the Server

```bash
# Stdio mode (for local MCP clients like Claude Desktop)
patchfort

# HTTP mode (for remote access)
GHTRIAGE_TRANSPORT=http GHTRIAGE_HTTP_BEARER_TOKENS=your_secret_token patchfort

# Docker
docker run -e GHTRIAGE_GITHUB_TOKEN -e GHTRIAGE_ALLOWED_REPOS -e GHTRIAGE_TIERS \
  -e GHTRIAGE_HANDLE_SECRET -e GHTRIAGE_TRANSPORT=http \
  -e GHTRIAGE_HTTP_BEARER_TOKENS \
  -p 8080:8080 patchfort:dev
```

### CLI Commands

```bash
# Show version info
patchfort --version

# Validate configuration and test GitHub token
patchfort --check-config
```

### MCP Client Configuration

Add to your MCP client configuration (e.g., Claude Desktop):

```json
{
  "mcpServers": {
    "patchfort": {
      "command": "patchfort",
      "env": {
        "GHTRIAGE_GITHUB_TOKEN": "your_token_here",
        "GHTRIAGE_TIERS": "read,triage",
        "GHTRIAGE_ALLOWED_REPOS": "owner/repo"
      }
    }
  }
}
```

For HTTP transport, use the MCP Inspector or a compatible HTTP client with bearer token authentication.

## Capability Tiers

| Tier | Tools | Use Case |
|------|-------|----------|
| `read` (default) | `get_policy`, `list_labels`, `search_issues`, `get_issue`, `get_pull_request`, `list_pr_files`, `get_pr_diff` | Read-only inspection |
| `triage` | + `propose_labels`, `apply_labels` | Label management (propose → confirm → apply) |
| `write` | + `propose_comment`, `post_comment` | Comment posting (propose → confirm → post) |

Enable tiers via `GHTRIAGE_TIERS=read,triage,write`.

## Workflow Example

```
User: Triage issue #42 in acme/widgets
AI:   [get_issue] → bug report about crash, signals: none
      Suggested labels: bug, needs-repro. Remove: needs-triage.
      [propose_labels] → preview + handle ghm1.abc123...
      "Here's exactly what I'll change. OK to apply?"
User: Yes
AI:   [apply_labels handle=ghm1.abc123...] → labels now: bug, needs-repro, windows
```

## Documentation

- [Changelog](CHANGELOG.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Security Model & Threat Model](docs/THREAT_MODEL.md)
- [Build Specification](BUILD_SPEC.md)
- [Human Tasks Checklist](docs/TODO_HUMAN.md)
- [Decisions Log](docs/DECISIONS.md)
- [Roadmap](docs/ROADMAP.md)
- [Smoke Test](docs/SMOKE_TEST.md)
- [Demo Transcript](docs/demo-transcript.md)

## Security

This project implements comprehensive security controls (S1–S12):

- **Prompt injection defenses** - Sanitization, wrapping, signal detection
- **HMAC-signed, expiring, single-use handles** - Two-step propose/commit
- **Secret redaction** - Tokens never appear in logs, errors, or output
- **Rate limiting** - Per-principal token buckets
- **Strict input validation** - Extra fields forbidden, qualifiers stripped
- **No destructive actions** - No delete/close/merge/edit tools exist
- **Stateless** - Spec 2026-07-28 compliant, no sessions

See [SECURITY.md](SECURITY.md) for security policy and responsible disclosure.

## Development

```bash
# Clone and set up
git clone https://github.com/chaitanyabhujbal912006-afk/patchfort.git
cd patchfort
uv venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows
uv pip install -e ".[dev]"

# Run checks
make check  # lint, format, type-check, test, coverage

# Run specific test suites
uv run pytest tests/unit -q
uv run pytest tests/tools -q
uv run pytest tests/protocol -q
```

## License

MIT License - see [LICENSE](LICENSE) file for details.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## Acknowledgments

Built following the Model Context Protocol specification (2026-07-28) and designed for safe AI-assisted GitHub triage workflows.
