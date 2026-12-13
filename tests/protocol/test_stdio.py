"""Protocol tests for stdio transport."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from patchfort.config import Settings
from patchfort.server import build_server

READ_TOOLS = {
    "get_policy",
    "list_labels",
    "search_issues",
    "get_issue",
    "get_pull_request",
    "list_pr_files",
    "get_pr_diff",
    "_create_task_tool",
}


def make_settings(tiers: str = "read") -> Settings:
    kwargs: dict[str, str] = {
        "github_token": "ghp_test1234567890123456789012345678901234",
        "allowed_repos": "test/repo1,test/repo2",
        "tiers": tiers,
    }
    if "triage" in tiers or "write" in tiers:
        kwargs["handle_secret"] = "0" * 64
    return Settings(**kwargs)


class TestStdioToolsList:
    async def test_read_only_exposes_read_tools(self):
        settings = make_settings("read")
        mcp, _, _ = build_server(settings)
        tools = await mcp.list_tools()
        names = {t.name for t in tools}
        assert names == READ_TOOLS

    async def test_triage_tier_adds_propose_labels_and_apply(self):
        settings = make_settings("read,triage")
        mcp, _, _ = build_server(settings)
        tools = await mcp.list_tools()
        names = {t.name for t in tools}
        assert "propose_labels" in names
        assert "apply_labels" in names

    async def test_write_tier_adds_comment_tools(self):
        settings = make_settings("read,triage,write")
        mcp, _, _ = build_server(settings)
        tools = await mcp.list_tools()
        names = {t.name for t in tools}
        assert "propose_comment" in names
        assert "post_comment" in names

    async def test_default_config_no_write_tools(self):
        settings = make_settings("read")
        mcp, _, _ = build_server(settings)
        tools = await mcp.list_tools()
        names = {t.name for t in tools}
        assert "propose_labels" not in names
        assert "propose_comment" not in names


class TestStdioStdoutCleanliness:
    def test_no_stdout_output_on_idle(self):
        class _Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"resources":{}}')

            def log_message(self, format, *args):  # noqa: A002, ARG002
                pass

        srv = HTTPServer(("127.0.0.1", 0), _Handler)
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            env = os.environ.copy()
            for proxy_var in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
                env.pop(proxy_var, None)
            env["GHTRIAGE_GITHUB_TOKEN"] = "ghp_test1234567890123456789012345678901234"
            env["GHTRIAGE_ALLOWED_REPOS"] = "test/repo1"
            env["GHTRIAGE_TIERS"] = "read"
            env["GHTRIAGE_GITHUB_API_URL"] = f"http://127.0.0.1:{port}"
            proc = subprocess.run(
                [sys.executable, "-m", "patchfort"],
                input="",
                capture_output=True,
                text=True,
                timeout=10,
                env=env,
            )
            # stdout must be empty or contain only valid JSON protocol frames
            for line in proc.stdout.splitlines():
                if line.strip():
                    json.loads(line)
        finally:
            srv.shutdown()
            srv.server_close()
