"""Main entry point for patchfort MCP server."""

import argparse
import asyncio
import hmac
import sys

import uvicorn
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from .config import Settings
from .server import build_server


class BearerAuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, tokens):
        super().__init__(app)
        self._tokens = tuple(tokens)

    async def dispatch(self, request, call_next):
        if request.url.path == "/healthz":
            return await call_next(request)
        auth = request.headers.get("authorization", "")
        if not auth.lower().startswith("bearer "):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        token = auth[7:].strip()
        if not any(hmac.compare_digest(token, t) for t in self._tokens):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        return await call_next(request)




async def async_main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", action="store_true")
    parser.add_argument("--check-config", action="store_true")
    args = parser.parse_args()

    if args.version:
        from . import __version__
        try:
            from mcp import __version__ as mcp_version
        except Exception:
            mcp_version = "unknown"
        print(f"patchfort {__version__} (mcp SDK {mcp_version}, spec 2026-07-28)")
        return

    try:
        settings = Settings()  # type: ignore[call-arg]
    except Exception as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)

    if args.check_config:
        try:
            # build deps to validate token
            mcp, deps = build_server(settings)
            await deps.github.startup_check(settings.allow_broad_token)
            await deps.github.close()
            print("Configuration OK")
            print(f"  tiers: {settings.tiers}")
            print(f"  allowed_repos: {settings.allowed_repos}")
            return
        except Exception as exc:
            print(f"Configuration check failed: {exc}", file=sys.stderr)
            sys.exit(1)

    mcp, deps = build_server(settings)

    try:
        await deps.github.startup_check(settings.allow_broad_token)
    except Exception as exc:
        print(f"GitHub token validation failed: {exc}", file=sys.stderr)
        await deps.github.close()
        sys.exit(1)

    try:
        if settings.transport == "stdio":
            mcp.run(transport="stdio")
        else:
            from mcp.server.transport_security import TransportSecuritySettings

            ts = TransportSecuritySettings(
                enable_dns_rebinding_protection=True,
                allowed_hosts=[settings.http_host, f"{settings.http_host}:{settings.http_port}"],
                allowed_origins=list(settings.origins),
            )
            from starlette.responses import PlainTextResponse
            app = mcp.streamable_http_app(stateless_http=True, transport_security=ts)
            app.add_route("/healthz", lambda r: PlainTextResponse("ok"), methods=["GET"])
            app.add_middleware(BearerAuthMiddleware, tokens=settings.bearer_tokens)
            config = uvicorn.Config(app, host=settings.http_host, port=settings.http_port, log_level="info")
            server = uvicorn.Server(config)
            await server.serve()
    finally:
        await deps.github.close()


def main() -> None:
    """Main entry point."""
    try:
        asyncio.run(async_main())
    except KeyboardInterrupt:
        print("\nShutting down...", file=sys.stderr)
    except Exception as exc:
        print(f"Fatal error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
