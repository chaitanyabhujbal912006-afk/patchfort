"""Stateless Streamable HTTP protocol and security tests (§10.4)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import respx

from patchfort.__main__ import build_http_app
from patchfort.config import Settings
from patchfort.server import principal_for_token

TOKEN_A = "a" * 32
TOKEN_B = "b" * 32
HANDLE_SECRET = "c" * 64
API = "https://api.github.com"


def _http_settings(store_path: Path | None = None) -> Settings:
    return Settings(
        github_token="ghp_test1234567890123456789012345678901234",
        allowed_repos="test/repo1",
        tiers="read,triage,write",
        transport="http",
        http_host="127.0.0.1",
        http_port=8080,
        http_bearer_tokens=f"{TOKEN_A},{TOKEN_B}",
        handle_secret=HANDLE_SECRET,
        handle_store_path=str(store_path) if store_path else None,
    )


def _headers(token: str = TOKEN_A, **extra: str) -> dict[str, str]:
    base = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "MCP-Protocol-Version": "2026-07-28",
    }
    base.update(extra)
    return base


def _mcp_body(
    req_id: int, method: str, params: dict[str, object] | None = None
) -> dict[str, object]:
    merged_params: dict[str, object] = dict(params or {})
    merged_params["_meta"] = {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {},
    }
    return {"jsonrpc": "2.0", "id": req_id, "method": method, "params": merged_params}


def _parse_mcp_json(resp: httpx.Response) -> dict[str, object]:
    ct = resp.headers.get("content-type", "")
    if "application/json" in ct:
        return resp.json()  # type: ignore[no-any-return]
    for line in resp.text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[6:])  # type: ignore[no-any-return]
    raise AssertionError(f"Unexpected MCP response: {resp.status_code} {resp.text}")


class TestHttpAuthAndTransport:
    async def test_S9_healthz_and_bearer_auth(self) -> None:
        app, deps = build_http_app(_http_settings())
        try:
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8080"
                ) as client,
            ):
                health = await client.get("/healthz")
                assert health.status_code == 200
                assert health.text == "ok"

                unauth = await client.post(
                    "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
                )
                assert unauth.status_code == 401

                bad = await client.post(
                    "/mcp",
                    headers=_headers(token="wrong" * 8),
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                )
                assert bad.status_code == 401
        finally:
            await deps.github.close()

    async def test_S9_foreign_origin_and_bad_host_rejected(self) -> None:
        app, deps = build_http_app(_http_settings())
        try:
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8080"
                ) as client,
            ):
                bad_origin = await client.post(
                    "/mcp",
                    headers=_headers(Origin="https://evil.example"),
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                )
                assert bad_origin.status_code in (400, 403, 421)

                bad_host = await client.post(
                    "/mcp",
                    headers=_headers(Host="evil.example:8080"),
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                )
                assert bad_host.status_code in (400, 403, 421)
        finally:
            await deps.github.close()

    async def test_stateless_tools_list_without_session(self) -> None:
        app, deps = build_http_app(_http_settings())
        try:
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8080"
                ) as client,
            ):
                resp = await client.post(
                    "/mcp",
                    headers=_headers(**{"Mcp-Method": "tools/list"}),
                    json=_mcp_body(1, "tools/list"),
                )
                assert resp.status_code == 200
                assert "mcp-session-id" not in {k.lower() for k in resp.headers}
                payload = _parse_mcp_json(resp)
                tools = payload["result"]["tools"]  # type: ignore[index]
                assert any(t["name"] == "get_policy" for t in tools)
        finally:
            await deps.github.close()

    async def test_S4_cross_instance_and_cross_principal_handles(self, tmp_path: Path) -> None:
        db = tmp_path / "shared.sqlite"
        app_a, deps_a = build_http_app(_http_settings(db))
        app_b, deps_b = build_http_app(_http_settings(db))
        assert principal_for_token(TOKEN_A) != principal_for_token(TOKEN_B)

        try:
            with respx.mock(assert_all_called=False) as mock:
                mock.get(f"{API}/repos/test/repo1/issues/1").mock(
                    return_value=httpx.Response(200, json={"number": 1, "title": "Bug"})
                )
                mock.get(f"{API}/repos/test/repo1/labels").mock(
                    return_value=httpx.Response(200, json=[{"name": "bug"}])
                )
                mock.get(f"{API}/repos/test/repo1/issues/1/labels").mock(
                    return_value=httpx.Response(200, json=[{"name": "bug"}])
                )
                mock.post(f"{API}/repos/test/repo1/issues/1/labels").mock(
                    return_value=httpx.Response(200, json=[{"name": "bug"}])
                )

                async with (
                    app_a.router.lifespan_context(app_a),
                    app_b.router.lifespan_context(app_b),
                    httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=app_a), base_url="http://127.0.0.1:8080"
                    ) as client_a,
                    httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=app_b), base_url="http://127.0.0.1:8080"
                    ) as client_b,
                ):
                    propose = await client_a.post(
                        "/mcp",
                        headers=_headers(
                            token=TOKEN_A,
                            **{"Mcp-Method": "tools/call", "Mcp-Name": "propose_labels"},
                        ),
                        json=_mcp_body(
                            1,
                            "tools/call",
                            {
                                "name": "propose_labels",
                                "arguments": {"repo": "test/repo1", "number": 1, "add": ["bug"]},
                            },
                        ),
                    )
                    assert propose.status_code == 200
                    prop_data = _parse_mcp_json(propose)
                    handle = prop_data["result"]["structuredContent"]["handle"]  # type: ignore[index]

                    # Token B on instance B must be rejected (cross-principal)
                    wrong_user = await client_b.post(
                        "/mcp",
                        headers=_headers(
                            token=TOKEN_B,
                            **{"Mcp-Method": "tools/call", "Mcp-Name": "apply_labels"},
                        ),
                        json=_mcp_body(
                            2,
                            "tools/call",
                            {"name": "apply_labels", "arguments": {"handle": handle}},
                        ),
                    )
                    wrong_data = _parse_mcp_json(wrong_user)
                    assert wrong_data["result"]["isError"] is True  # type: ignore[index]

                    # Token A on instance B succeeds once
                    ok = await client_b.post(
                        "/mcp",
                        headers=_headers(
                            token=TOKEN_A,
                            **{"Mcp-Method": "tools/call", "Mcp-Name": "apply_labels"},
                        ),
                        json=_mcp_body(
                            3,
                            "tools/call",
                            {"name": "apply_labels", "arguments": {"handle": handle}},
                        ),
                    )
                    ok_data = _parse_mcp_json(ok)
                    assert ok_data["result"].get("isError") is not True  # type: ignore[index]

                    # Replay on instance A is rejected (shared SQLite store)
                    replay = await client_a.post(
                        "/mcp",
                        headers=_headers(
                            token=TOKEN_A,
                            **{"Mcp-Method": "tools/call", "Mcp-Name": "apply_labels"},
                        ),
                        json=_mcp_body(
                            4,
                            "tools/call",
                            {"name": "apply_labels", "arguments": {"handle": handle}},
                        ),
                    )
                    replay_data = _parse_mcp_json(replay)
                    assert replay_data["result"]["isError"] is True  # type: ignore[index]
        finally:
            await deps_a.github.close()
            await deps_b.github.close()
