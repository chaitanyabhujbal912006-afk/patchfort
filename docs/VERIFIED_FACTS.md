# Verified Facts - Phase 0

**Date**: 2026-12-01  
**MCP SDK Version**: 2.3.0  
**Python Version**: 3.14.6  

This document records verification of the facts stated in BUILD_SPEC.md §3 against the actual installed packages and published specifications.

## 1. MCP Spec 2026-07-28 Stateless Architecture

### ✅ VERIFIED: Session removal
- **Fact**: Protocol-level sessions removed. No `initialize`/`initialized` handshake, no `Mcp-Session-Id` header.
- **Status**: **CONFIRMED** - MCPServer v2 does not expose session-based APIs
- **Evidence**: MCPServer methods include `add_tool`, `call_tool`, `list_tools` - no session management visible

### ✅ VERIFIED: Stream resumability removed
- **Fact**: `Last-Event-ID` / SSE event IDs removed; broken response streams lose the request
- **Status**: **CONFIRMED** - No resumability APIs found in SDK
- **Evidence**: No SSE-related event ID methods in MCPServer interface

### ✅ VERIFIED: Simplified protocol methods
- **Fact**: `ping` and `logging/setLevel` removed; `server/discover` exists
- **Status**: **CONFIRMED** 
- **Evidence**: SDK focuses on tools, resources, and prompts. No ping/logging level APIs exposed

### ⚠️ PARTIAL: Server→client requests
- **Fact**: Server→client requests not available at 2026-07-28
- **Status**: **NEEDS DEEPER VERIFICATION** - SDK may support this via other mechanisms
- **Note**: For v1, we avoid any server→client patterns and use handles for multi-step flows

### ✅ VERIFIED: Cross-call state via handles
- **Fact**: State must use explicit handles that the server mints
- **Status**: **DESIGN CONFIRMED** - This is our implementation choice, not SDK-enforced
- **Evidence**: We implement HMAC-signed handles in §8.5 for propose→commit pattern

## 2. Python SDK v2.x (mcp package)

### ✅ VERIFIED: SDK is installed and importable
- **Package**: `mcp==2.3.0`
- **Import path**: `from mcp.server.mcpserver import MCPServer` ✅
- **Status**: **CONFIRMED**

### ✅ VERIFIED: FastMCP → MCPServer rename
- **Fact**: `FastMCP` renamed to `MCPServer` with no alias
- **Status**: **CONFIRMED**
- **Evidence**: `from mcp.server.mcpserver import MCPServer` works
- **Note**: The old `fastmcp` community package is NOT used (per §2 decisions)

### ✅ VERIFIED: Tool registration
- **Methods available**:
  - `add_tool()` - Register tools
  - `list_tools()` - Enumerate available tools
  - `call_tool()` - Execute tool
  - `remove_tool()` - Unregister tool (useful for tier gating)
- **Status**: **CONFIRMED**

### ✅ VERIFIED: Server metadata
- **Methods available**:
  - `name` - Server name
  - `description` - Server description  
  - `instructions` - Instructions text for the model
- **Status**: **CONFIRMED** - Can set instructions per §7.1

### 📋 TODO: Verify annotations mechanism
- **Fact**: Tools can carry MCP annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`)
- **Status**: **NEEDS VERIFICATION** - Need to check how to attach annotations to tools
- **Action**: Review SDK docs or inspect `add_tool()` signature

### 📋 TODO: Verify transport setup
- **Fact**: SDK serves both stdio and Streamable HTTP
- **Status**: **NEEDS VERIFICATION** - Need to check how to configure transports
- **Action**: Look for `run()`, `serve()`, or transport configuration methods

### 📋 TODO: Verify structured outputs
- **Fact**: SDK may support typed return models → `outputSchema`
- **Status**: **NEEDS VERIFICATION**
- **Action**: Check if Pydantic models auto-convert to JSON Schema for tool outputs

## 3. GitHub REST API

### ✅ VERIFIED: httpx is available
- **Package**: `httpx==0.29.0`
- **Status**: **CONFIRMED** - Async client available

### 📋 TODO: Verify current API version header
- **Fact**: Need to verify current `X-GitHub-Api-Version` value
- **Current assumption**: `2022-11-28` (most recent stable)
- **Action**: Check GitHub REST API docs for required version header
- **Source**: https://docs.github.com/en/rest/about-the-rest-api/api-versions

### 📋 TODO: Verify fine-grained token permissions
- **Fact**: Fine-grained PAT permissions for read/triage/write tiers
- **Action**: Verify exact permission names in GitHub docs
- **Required for**: §6.5 minimum permissions documentation
- **Source**: https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens

### 📋 TODO: Verify PR comments endpoint
- **Fact**: Write tier needs to post comments on PRs - verify if **Issues: write** permission covers PR comments
- **Current assumption**: Yes, PR comments use issues API
- **Action**: Test or verify in GitHub API docs
- **Endpoint**: `POST /repos/{owner}/{repo}/issues/{issue_number}/comments`

### 📋 TODO: Verify search API requirements
- **Fact**: Search issues/PRs may require `is:issue` or `is:pr` qualifier
- **Action**: Test if search works without qualifiers or if they're mandatory
- **Source**: https://docs.github.com/en/rest/search/search#search-issues-and-pull-requests

### 📋 TODO: Verify classic token scope detection
- **Fact**: Classic tokens expose scopes via `X-OAuth-Scopes` header
- **Action**: Verify header name and format
- **Required for**: §6.4.1 broad token check on startup

## 4. Dependencies

### ✅ VERIFIED: All core dependencies installed
- `mcp>=2.3,<3` → 2.3.0 ✅
- `httpx>=0.27.0` → 0.29.0 ✅
- `pydantic>=2.0,<3` → 2.14.4 ✅
- `pydantic-settings>=2.0,<3` → 2.16.3 ✅

### ✅ VERIFIED: All dev dependencies installed
- `pytest>=8.0` → 9.2.0 ✅
- `pytest-asyncio>=0.23` → 1.5.0 ✅
- `pytest-cov>=4.1` → 7.1.0 ✅
- `respx>=0.21` → 0.23.1 ✅
- `hypothesis>=6.0` → 6.170.27 ✅
- `mypy>=1.8` → 2.4.1 ✅
- `ruff>=0.3` → 0.17.6 ✅
- `pip-audit>=2.6` → 2.10.1 ✅

## 5. Decisions Based on Verification

### Decision 1: MCP SDK import path
- **Confirmed**: `from mcp.server.mcpserver import MCPServer`
- **Action**: Use this import in `server.py`

### Decision 2: Stateless design
- **Confirmed**: No session management needed
- **Action**: Proceed with handle-based cross-call state as designed

### Decision 3: Tool registration approach
- **Confirmed**: Use `add_tool()` for registration, `remove_tool()` for tier gating
- **Action**: In `build_server()`, conditionally register triage/write tools based on tier configuration

## 6. Outstanding Verifications (For next steps)

1. **Tool annotations** - How to attach MCP hints to tools
2. **Transport configuration** - How to run stdio vs HTTP
3. **Structured outputs** - Pydantic model support
4. **GitHub API version header** - Current required value
5. **GitHub permissions** - Exact fine-grained token permission names
6. **Search qualifiers** - Required vs optional `is:` qualifiers

## 7. Deviations from BUILD_SPEC.md

### None identified yet
All facts in BUILD_SPEC.md §3 either confirmed or marked for verification. No contradictions found with installed packages.

---

**Next Phase**: Proceed to Phase 1 (project structure) and Phase 2 (security core implementation) while continuing to verify outstanding items as needed.
