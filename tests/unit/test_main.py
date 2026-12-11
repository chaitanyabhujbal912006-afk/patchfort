"""Tests for __main__ CLI flags and entry point."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from patchfort.server import principal_for_token


def test_version_flag() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "patchfort", "--version"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert proc.returncode == 0
    assert "patchfort" in proc.stdout
    assert "2026-07-28" in proc.stdout


def test_check_config_failure_exits_nonzero() -> None:
    env = os.environ.copy()
    env.pop("GHTRIAGE_GITHUB_TOKEN", None)
    env.pop("GHTRIAGE_ALLOWED_REPOS", None)
    proc = subprocess.run(
        [sys.executable, "-m", "patchfort", "--check-config"],
        capture_output=True,
        text=True,
        timeout=10,
        env=env,
    )
    assert proc.returncode != 0


def test_check_config_success_offline() -> None:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"resources":{}}')

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002, ARG002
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
            [sys.executable, "-m", "patchfort", "--check-config"],
            capture_output=True,
            text=True,
            timeout=10,
            env=env,
        )
        assert proc.returncode == 0
        assert "Configuration OK" in proc.stdout
    finally:
        srv.shutdown()
        srv.server_close()


def test_principal_for_token_is_16_hex_chars() -> None:
    p1 = principal_for_token("token-one")
    p2 = principal_for_token("token-two")
    assert len(p1) == 16
    assert p1 != p2
    assert p1 == principal_for_token("token-one")
