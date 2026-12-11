"""Integration tests driving all 11 MCP tool wrappers through MCPServer.call_tool."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import respx

from patchfort.config import Settings
from patchfort.server import build_server

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "github"
API = "https://api.github.com"


def _load(name: str) -> object:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _make_settings(tmp_path: Path) -> Settings:
    return Settings(
        github_token="ghp_test1234567890123456789012345678901234",
        allowed_repos="test/repo1",
        tiers="read,triage,write",
        handle_secret="a" * 64,
        handle_store_path=str(tmp_path / "consumed.sqlite"),
    )


def _extract_payload(result: object) -> dict[str, object]:
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        return structured
    content = getattr(result, "content", [])
    return json.loads(content[0].text)  # type: ignore[union-attr]


class TestServerToolWrappers:
    async def test_read_tools_via_call_tool(self, tmp_path: Path) -> None:
        settings = _make_settings(tmp_path)
        mcp, deps, _ = build_server(settings)

        try:
            with respx.mock:
                respx.get(f"{API}/repos/test/repo1/labels").mock(
                    return_value=httpx.Response(200, json=_load("labels.json"))
                )
                respx.get(f"{API}/search/issues").mock(
                    return_value=httpx.Response(
                        200, json={"total_count": 1, "items": [_load("issue.json")]}
                    )
                )
                respx.get(f"{API}/repos/test/repo1/issues/42").mock(
                    return_value=httpx.Response(200, json=_load("issue.json"))
                )
                respx.get(f"{API}/repos/test/repo1/issues/42/comments").mock(
                    return_value=httpx.Response(200, json=_load("comments.json"))
                )
                respx.get(f"{API}/repos/test/repo1/pulls/7").mock(
                    side_effect=[
                        httpx.Response(200, json=_load("pull_request.json")),
                        httpx.Response(200, text="diff --git a/x.py b/x.py\n+ok\n"),
                    ]
                )
                respx.get(f"{API}/repos/test/repo1/pulls/7/files").mock(
                    return_value=httpx.Response(
                        200,
                        json=[
                            {
                                "filename": "x.py",
                                "status": "modified",
                                "additions": 1,
                                "deletions": 0,
                                "changes": 1,
                            }
                        ],
                    )
                )

                policy = _extract_payload(await mcp.call_tool("get_policy", {}))
                assert policy["name"] == "patchfort"

                labels = _extract_payload(
                    await mcp.call_tool("list_labels", {"repo": "test/repo1"})
                )
                assert len(labels["labels"]) == 3  # type: ignore[arg-type]

                search = _extract_payload(
                    await mcp.call_tool("search_issues", {"repo": "test/repo1", "query": "crash"})
                )
                assert search["total_count"] == 1

                issue = _extract_payload(
                    await mcp.call_tool(
                        "get_issue",
                        {"repo": "test/repo1", "number": 42, "include_comments": True},
                    )
                )
                assert issue["number"] == 42
                assert len(issue["comments"]) == 1  # type: ignore[arg-type]

                pr = _extract_payload(
                    await mcp.call_tool("get_pull_request", {"repo": "test/repo1", "number": 7})
                )
                assert pr["number"] == 7

                files = _extract_payload(
                    await mcp.call_tool("list_pr_files", {"repo": "test/repo1", "number": 7})
                )
                assert files["files"][0]["filename"] == "x.py"  # type: ignore[index]

                diff = _extract_payload(
                    await mcp.call_tool("get_pr_diff", {"repo": "test/repo1", "number": 7})
                )
                assert diff["files_included"] == 1
        finally:
            await deps.github.close()

    async def test_triage_and_write_tools_via_call_tool(self, tmp_path: Path) -> None:
        settings = _make_settings(tmp_path)
        mcp, deps, _ = build_server(settings)

        try:
            with respx.mock:
                respx.get(f"{API}/repos/test/repo1/issues/42").mock(
                    return_value=httpx.Response(200, json=_load("issue.json"))
                )
                respx.get(f"{API}/repos/test/repo1/labels").mock(
                    return_value=httpx.Response(200, json=_load("labels.json"))
                )
                respx.get(f"{API}/repos/test/repo1/issues/42/labels").mock(
                    return_value=httpx.Response(
                        200, json=[{"name": "bug"}, {"name": "enhancement"}]
                    )
                )
                respx.post(f"{API}/repos/test/repo1/issues/42/labels").mock(
                    return_value=httpx.Response(
                        200, json=[{"name": "bug"}, {"name": "enhancement"}]
                    )
                )
                respx.post(f"{API}/repos/test/repo1/issues/42/comments").mock(
                    return_value=httpx.Response(
                        200,
                        json={
                            "id": 99,
                            "html_url": "https://github.com/test/repo1/issues/42#issuecomment-99",
                        },
                    )
                )

                prop_lbl = _extract_payload(
                    await mcp.call_tool(
                        "propose_labels",
                        {"repo": "test/repo1", "number": 42, "add": ["enhancement"]},
                    )
                )
                applied = _extract_payload(
                    await mcp.call_tool("apply_labels", {"handle": prop_lbl["handle"]})
                )
                assert "enhancement" in applied["resulting_labels"]  # type: ignore[operator]

                prop_cmt = _extract_payload(
                    await mcp.call_tool(
                        "propose_comment",
                        {"repo": "test/repo1", "number": 42, "body": "Thanks for reporting."},
                    )
                )
                posted = _extract_payload(
                    await mcp.call_tool("post_comment", {"handle": prop_cmt["handle"]})
                )
                assert posted["comment_id"] == 99
        finally:
            await deps.github.close()
