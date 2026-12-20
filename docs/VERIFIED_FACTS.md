# Verified SDK and API Facts

Checked on 2026-12-20 against the installed packages and the linked primary documentation.

## Installed environment

- Python: 3.14.6 in the local development environment. CI exercises Python 3.11, 3.12, and 3.13.
- MCP Python SDK: `mcp==2.4.0`; protocol types: `mcp-types==2.4.0`.
- The project requires Python 3.11 or newer and pins the SDK major line with `mcp>=2.3,<3`.
- The MCP SDK package is on PyPI as `mcp`; its current v2 docs require Python 3.11+.

## MCP SDK API

The following signatures were inspected in the installed `mcp==2.4.0` package:

```text
from mcp.server.mcpserver import MCPServer
MCPServer(name=None, ..., extensions=None, ..., cache_hints=None, ...)
MCPServer.add_tool(self, fn, name=None, title=None, description=None,
                  annotations=None, icons=None, meta=None, structured_output=None)
MCPServer.run(self, transport='stdio', **kwargs)
MCPServer.run_stdio_async(self)
MCPServer.run_streamable_http_async(self, *, host='127.0.0.1', port=8000,
                                    ..., stateless_http=False,
                                    transport_security=None)
MCPServer.streamable_http_app(self, *, ..., stateless_http=False,
                              transport_security=None, host='127.0.0.1')
```

- The v2 high-level class is imported from `mcp.server.mcpserver`. Its constructor takes server metadata, dependencies, extensions, and cache hints; transport host and port belong to the transport runner/app builder.
- Tool annotations are passed as `annotations=ToolAnnotations(...)` to `add_tool()` (or the decorator). The project registers tools with `add_tool()` in `src/patchfort/server.py`.
- Structured output is enabled with `structured_output=True` and a supported annotated return type. Patchfort currently returns its existing text-oriented tool results and does not opt into structured output.
- `cache_hints` is an SDK constructor argument. Patchfort does not configure tool-list cache hints; do not claim a custom `ttlMs` value is set.
- `server/discover` is registered by the SDK low-level server. Its default handler derives supported modern protocol versions, capabilities, and instructions from server state. It can be replaced through the low-level `add_request_handler("server/discover", ...)` hook; patchfort uses the SDK default.
- SDK v2 handles modern `server/discover` clients and older protocol revisions at the protocol boundary. The SDK release notes describe this compatibility behavior.
- The v2 SDK removed the old `FastMCP` import path; use `MCPServer` from `mcp.server.mcpserver`.
- The Tasks extension in this repository is locally implemented and process-local; it does not provide durable or cross-instance task routing.

### Transport and HTTP security

- Stdio: call `await server.run_stdio_async()` or `server.run(transport="stdio")`.
- Streamable HTTP: call `await server.run_streamable_http_async(host=..., port=..., stateless_http=True)` or mount `server.streamable_http_app(...)` in an ASGI app. Patchfort uses the ASGI app builder so its own bearer-auth middleware can wrap it.
- `TransportSecuritySettings` in `mcp.server.transport_security` accepts `enable_dns_rebinding_protection`, `allowed_hosts`, and `allowed_origins` (among other validation flags). Patchfort supplies the configured host/origins and enables DNS rebinding protection.
- Patchfort performs bearer authentication in `src/patchfort/__main__.py` middleware. A token principal is bound in a `ContextVar` and read by tools through `current_principal()` in `src/patchfort/server.py`.
- The SDK has in-memory server/client testing utilities; this repository also tests the ASGI app with Starlette's test client and sends raw JSON-RPC HTTP requests in `tests/protocol/test_http_stateless.py`.
- The MCP Inspector command used by this repository is `npx @modelcontextprotocol/inspector uv run patchfort` (`scripts/dev_inspector.sh`). It requires Node/npm and a configured GitHub token for live GitHub calls.

## GitHub REST API

- Current supported REST API version on the check date: `2026-03-10`. The GitHub API client sends `X-GitHub-Api-Version: 2026-03-10`.
- Issue search returns both issues and pull requests by default. Patchfort deliberately adds `is:issue` or `is:pr` to restrict results by requested kind; the qualifier is a product choice, not an API requirement.
- Read operations need repository metadata read access and Issues read and Pull requests read for the covered endpoints. Label add/remove and issue comments accept Issues write or Pull requests write. Since comments on PRs use the issue-comments endpoint, Issues write is sufficient for those comments.
- The startup check inspects `X-OAuth-Scopes` for classic-token warnings. Fine-grained tokens do not expose classic OAuth scopes through that header, so this is only a best-effort warning and does not establish effective permissions.
- Do not infer that a token has access from these static permission names: repository selection, organization policy, and resource visibility can still deny an individual call.

## Primary references

- [MCP Python SDK installation](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/get-started/installation.md)
- [MCP Python SDK v2 changes](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/whats-new.md)
- [MCP Python SDK migration guide](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/migration.md)
- [GitHub REST API versions](https://docs.github.com/en/rest/about-the-rest-api/api-versions)
- [GitHub label endpoints and permissions](https://docs.github.com/en/rest/issues/labels)
- [GitHub issue comment endpoints and permissions](https://docs.github.com/en/rest/issues/comments)
- [GitHub issue and pull request search qualifiers](https://docs.github.com/en/search-github/searching-on-github/searching-issues-and-pull-requests)

## Decisions and deviations

- The repository is distributed, imported, and invoked as `patchfort`. `BUILD_SPEC.md` has been reconciled to this repository identity; the old `gh-triage-mcp` naming in the original brief was superseded by the checked-in package metadata and code.
- The GitHub REST API version was advanced from `2022-11-28` to `2026-03-10` based on GitHub's current version documentation.
- The local SDK was advanced from 2.3.0 to 2.4.0 and `uv.lock` refreshed. The project still permits later compatible 2.x releases under its upper bound; repeat these checks after dependency updates.
- An installed MCP version number is available from package metadata. The decision note claiming it was unavailable is stale and should be removed.
