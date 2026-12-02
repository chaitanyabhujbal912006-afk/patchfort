"""Tests for the async GitHub REST client (respx-mocked, offline)."""

from __future__ import annotations

import httpx
import pytest
import respx

from patchfort.errors import NotFound, RateLimited, UpstreamError, ValidationFailed
from patchfort.github import GitHubClient, build_search_query

API = "https://api.github.com"
TOKEN = "ghp_TESTTOKEN1234567890123456789012345678"


@pytest.fixture
async def client():
    c = GitHubClient(token=TOKEN, api_url=API, version="0.1.0")
    yield c
    await c.close()


class TestBuildSearchQuery:
    def test_basic_query(self):
        q = build_search_query(
            repo="a/b", kind="issue", query="crash", state="open", labels=[], author=None
        )
        assert "repo:a/b" in q
        assert "is:issue" in q
        assert "state:open" in q
        assert "crash" in q

    def test_pr_kind(self):
        q = build_search_query(repo="a/b", kind="pr", query="", state="all", labels=[], author=None)
        assert "is:pr" in q
        assert "state:" not in q  # all -> no state qualifier

    def test_qualifier_smuggling_stripped(self):
        q = build_search_query(
            repo="a/b",
            kind="issue",
            query="repo:evil/x org:bad\nis:pr",
            state="open",
            labels=[],
            author=None,
        )
        assert "repo:evil" not in q  # colon stripped from free text
        assert "\n" not in q
        assert q.count("repo:") == 1  # only the server-controlled one

    def test_label_sanitized(self):
        q = build_search_query(
            repo="a/b", kind="issue", query="", state="open", labels=['a"b'], author=None
        )
        assert 'label:"ab"' in q

    def test_invalid_author_rejected(self):
        with pytest.raises(ValidationFailed):
            build_search_query(
                repo="a/b",
                kind="issue",
                query="",
                state="open",
                labels=[],
                author="bad user!",
            )

    def test_valid_author(self):
        q = build_search_query(
            repo="a/b", kind="issue", query="", state="open", labels=[], author="octo-test"
        )
        assert "author:octo-test" in q


class TestStatusMapping:
    @respx.mock
    async def test_404_not_found(self, client):
        respx.get(f"{API}/repos/a/b/issues/1").mock(return_value=httpx.Response(404, json={}))
        with pytest.raises(NotFound):
            await client.get_issue("a/b", 1)

    @respx.mock
    async def test_401_upstream(self, client):
        respx.get(f"{API}/repos/a/b/issues/1").mock(return_value=httpx.Response(401, json={}))
        with pytest.raises(UpstreamError, match="rejected"):
            await client.get_issue("a/b", 1)

    @respx.mock
    async def test_403_rate_limited(self, client):
        respx.get(f"{API}/repos/a/b/issues/1").mock(
            return_value=httpx.Response(403, headers={"x-ratelimit-remaining": "0"}, json={})
        )
        with pytest.raises(RateLimited):
            await client.get_issue("a/b", 1)

    @respx.mock
    async def test_403_permission(self, client):
        respx.get(f"{API}/repos/a/b/issues/1").mock(return_value=httpx.Response(403, json={}))
        with pytest.raises(UpstreamError, match="permission"):
            await client.get_issue("a/b", 1)

    @respx.mock
    async def test_500_upstream(self, client):
        respx.get(f"{API}/repos/a/b/issues/1").mock(return_value=httpx.Response(500, json={}))
        with pytest.raises(UpstreamError, match="500"):
            await client.get_issue("a/b", 1)

    @respx.mock
    async def test_token_never_in_error(self, client):
        respx.get(f"{API}/repos/a/b/issues/1").mock(
            return_value=httpx.Response(500, text=f"leak {TOKEN}")
        )
        with pytest.raises(UpstreamError) as exc:
            await client.get_issue("a/b", 1)
        assert TOKEN not in str(exc.value)


class TestRetries:
    @respx.mock
    async def test_get_retries_on_502(self, client, monkeypatch):
        async def _instant(*_a, **_k):
            return None

        monkeypatch.setattr("asyncio.sleep", _instant)
        route = respx.get(f"{API}/repos/a/b/issues/1").mock(
            side_effect=[
                httpx.Response(502, json={}),
                httpx.Response(200, json={"number": 1}),
            ]
        )
        result = await client.get_issue("a/b", 1)
        assert result["number"] == 1
        assert route.call_count == 2

    @respx.mock
    async def test_post_not_retried(self, client, monkeypatch):
        async def _instant(*_a, **_k):
            return None

        monkeypatch.setattr("asyncio.sleep", _instant)
        route = respx.post(f"{API}/repos/a/b/issues/1/labels").mock(
            return_value=httpx.Response(502, json={})
        )
        with pytest.raises(UpstreamError):
            await client.add_labels("a/b", 1, ["bug"])
        assert route.call_count == 1

    @respx.mock
    async def test_get_transport_error_gives_up(self, client, monkeypatch):
        async def _instant(*_a, **_k):
            return None

        monkeypatch.setattr("asyncio.sleep", _instant)
        respx.get(f"{API}/repos/a/b/issues/1").mock(side_effect=httpx.ConnectError("boom"))
        with pytest.raises(UpstreamError, match="connect"):
            await client.get_issue("a/b", 1)


class TestListEndpoints:
    @respx.mock
    async def test_list_labels_returns_list(self, client):
        respx.get(f"{API}/repos/a/b/labels").mock(
            return_value=httpx.Response(200, json=[{"name": "bug", "color": "fff"}])
        )
        labels = await client.list_labels("a/b")
        assert labels[0]["name"] == "bug"

    @respx.mock
    async def test_list_comments_returns_list(self, client):
        respx.get(f"{API}/repos/a/b/issues/1/comments").mock(
            return_value=httpx.Response(200, json=[{"id": 1}])
        )
        comments = await client.list_issue_comments("a/b", 1)
        assert comments[0]["id"] == 1

    @respx.mock
    async def test_add_labels_returns_list(self, client):
        route = respx.post(f"{API}/repos/a/b/issues/1/labels").mock(
            return_value=httpx.Response(200, json=[{"name": "bug"}])
        )
        result = await client.add_labels("a/b", 1, ["bug"])
        assert result[0]["name"] == "bug"
        assert route.calls[0].request.content  # body sent

    @respx.mock
    async def test_remove_label_404_ok(self, client):
        route = respx.delete(f"{API}/repos/a/b/issues/1/labels/bug").mock(
            return_value=httpx.Response(404, json={})
        )
        await client.remove_label("a/b", 1, "bug")  # should not raise
        assert route.called

    @respx.mock
    async def test_remove_label_encodes_name(self, client):
        route = respx.delete(url__regex=rf"{API}/repos/a/b/issues/1/labels/.*").mock(
            return_value=httpx.Response(200, json={})
        )
        await client.remove_label("a/b", 1, "help wanted")
        assert "help%20wanted" in str(route.calls[0].request.url)


class TestDiffStreaming:
    @respx.mock
    async def test_diff_byte_cap_truncates(self, client):
        big = "x" * 5000
        respx.get(f"{API}/repos/a/b/pulls/1").mock(return_value=httpx.Response(200, text=big))
        text, truncated = await client.stream_pr_diff("a/b", 1, max_bytes=1000)
        assert truncated is True
        assert len(text) <= 1000

    @respx.mock
    async def test_diff_under_cap(self, client):
        respx.get(f"{API}/repos/a/b/pulls/1").mock(
            return_value=httpx.Response(200, text="small diff")
        )
        text, truncated = await client.stream_pr_diff("a/b", 1, max_bytes=100000)
        assert truncated is False
        assert text == "small diff"


class TestStartupCheck:
    @respx.mock
    async def test_startup_ok(self, client):
        respx.get(f"{API}/rate_limit").mock(
            return_value=httpx.Response(200, json={"resources": {}})
        )
        await client.startup_check()

    @respx.mock
    async def test_startup_401(self, client):
        respx.get(f"{API}/rate_limit").mock(return_value=httpx.Response(401, json={}))
        with pytest.raises(UpstreamError):
            await client.startup_check()

    @respx.mock
    async def test_startup_broad_token_warns(self, client, capsys):
        respx.get(f"{API}/rate_limit").mock(
            return_value=httpx.Response(200, headers={"x-oauth-scopes": "repo, gist"}, json={})
        )
        await client.startup_check(allow_broad_token=False)
        err = capsys.readouterr().err
        assert "broad scopes" in err
