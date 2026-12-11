"""Main entry point for patchfort MCP server."""

import argparse
import asyncio
import hmac
import sys
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version
from typing import Any

import uvicorn
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.types import ASGIApp

from .config import Settings
from .oauth import OAuthValidator
from .server import (
    Deps,
    build_server,
    principal_for_token,
    reset_current_principal,
    set_current_principal,
)


class BearerAuthMiddleware(BaseHTTPMiddleware):
    """Bearer token authentication middleware supporting static tokens and OAuth 2.1 JWT."""

    def __init__(
        self,
        app: ASGIApp,
        static_tokens: Sequence[str],
        oauth_validator: OAuthValidator | None = None,
    ) -> None:
        super().__init__(app)
        self._static_tokens = tuple(static_tokens)
        self._oauth_validator = oauth_validator

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path == "/healthz":
            return await call_next(request)
        auth = request.headers.get("authorization", "")
        if not auth.lower().startswith("bearer "):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        token = auth[7:].strip()

        # Try static tokens first
        if any(hmac.compare_digest(token, t) for t in self._static_tokens):
            ctx_token = set_current_principal(principal_for_token(token))
            try:
                return await call_next(request)
            finally:
                reset_current_principal(ctx_token)

        # Try OAuth JWT validation
        if self._oauth_validator:
            try:
                principal = await self._oauth_validator.validate(token)
                ctx_token = set_current_principal(principal)
                try:
                    return await call_next(request)
                finally:
                    reset_current_principal(ctx_token)
            except Exception:
                pass

        return JSONResponse({"error": "unauthorized"}, status_code=401)


def build_http_app(settings: Settings) -> tuple[Any, Deps]:
    """Build Starlette HTTP ASGI app with bearer auth and transport security."""
    from mcp.server.transport_security import TransportSecuritySettings

    mcp, deps, _ = build_server(settings)
    ts = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[settings.http_host, f"{settings.http_host}:{settings.http_port}"],
        allowed_origins=list(settings.origins),
    )
    app = mcp.streamable_http_app(stateless_http=True, transport_security=ts)
    app.add_route("/healthz", lambda _r: PlainTextResponse("ok"), methods=["GET"])

    oauth_validator = None
    if settings.oauth_jwks_url:
        oauth_validator = OAuthValidator(settings)

    app.add_middleware(
        BearerAuthMiddleware,
        static_tokens=settings.bearer_tokens,
        oauth_validator=oauth_validator,
    )

    # Store oauth_validator for cleanup
    if oauth_validator:
        app.state.oauth_validator = oauth_validator

    return app, deps


async def async_main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", action="store_true")
    parser.add_argument("--check-config", action="store_true")
    args = parser.parse_args()

    if args.version:
        from . import __version__

        try:
            mcp_version = version("mcp")
        except PackageNotFoundError:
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
            mcp, deps, app_client = build_server(settings)
            await deps.github.startup_check(settings.allow_broad_token)
            await deps.github.close()
            if app_client:
                await app_client.close()
            print("Configuration OK")
            print(f"  tiers: {settings.tiers}")
            print(f"  allowed_repos: {settings.allowed_repos}")
            return
        except Exception as exc:
            print(f"Configuration check failed: {exc}", file=sys.stderr)
            sys.exit(1)

    mcp, deps, app_client = build_server(settings)

    try:
        await deps.github.startup_check(settings.allow_broad_token)
    except Exception as exc:
        print(f"GitHub token validation failed: {exc}", file=sys.stderr)
        await deps.github.close()
        if app_client:
            await app_client.close()
        sys.exit(1)

    try:
        if settings.transport == "stdio":
            mcp.run(transport="stdio")
        else:
            app, _ = build_http_app(settings)
            config = uvicorn.Config(
                app, host=settings.http_host, port=settings.http_port, log_level="info"
            )
            server = uvicorn.Server(config)
            await server.serve()
    finally:
        await deps.github.close()
        if app_client:
            await app_client.close()
        # Close OAuth validator if present
        if settings.oauth_jwks_url:
            oauth_validator = OAuthValidator(settings)
            await oauth_validator.close()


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
