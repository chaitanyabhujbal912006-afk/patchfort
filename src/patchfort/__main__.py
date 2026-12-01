"""Main entry point for patchfort MCP server."""

import asyncio
import sys

from .config import Settings
from .server import build_server


async def async_main() -> None:
    """Async main entry point."""
    # Load settings
    try:
        settings = Settings()
    except Exception as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        sys.exit(1)
    
    # Build server
    mcp, deps = build_server(settings)
    
    # Startup check
    try:
        await deps.github.startup_check(settings.allow_broad_token)
    except Exception as exc:
        print(f"GitHub token validation failed: {exc}", file=sys.stderr)
        await deps.github.close()
        sys.exit(1)
    
    # Run server
    try:
        if settings.transport == "stdio":
            # Stdio transport
            from mcp.server.stdio import stdio_server
            
            async with stdio_server() as (read_stream, write_stream):
                await mcp.run(read_stream, write_stream, mcp.create_initialization_options())
        else:
            # HTTP transport
            print(f"Starting patchfort HTTP server on {settings.http_host}:{settings.http_port}", file=sys.stderr)
            # TODO: Implement HTTP transport with bearer auth
            raise NotImplementedError("HTTP transport not yet implemented")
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
