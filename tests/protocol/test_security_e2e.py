"""End-to-end security scenarios and S1-S12 control traceability (§10.2, §10.3)."""

from __future__ import annotations

import ast
import json
import tomllib
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import ValidationError

from patchfort.allowlist import RepoPolicy
from patchfort.audit import AuditLogger
from patchfort.comment_policy import validate_and_process_comment
from patchfort.config import Settings
from patchfort.errors import (
    HandleReplayed,
    InvalidHandle,
    RepoNotAllowed,
    TierDisabled,
    UpstreamError,
    ValidationFailed,
)
from patchfort.github import GitHubClient, build_search_query
from patchfort.guard import Guard
from patchfort.handles import HandleCodec, InMemoryConsumedStore
from patchfort.models import ApplyLabelsInput, GetIssueInput, ProposeLabelsInput
from patchfort.ratelimit import RateLimiter
from patchfort.server import build_server
from patchfort.tools import read, triage

CANARY_TOKEN = "ghp_CANARYSECRET999999999999999999999999"

SETTINGS = Settings(
    github_token=CANARY_TOKEN,
    allowed_repos="test/repo1,test/repo2",
    tiers="read,triage,write",
    handle_secret="0" * 64,
)
POLICY = RepoPolicy(SETTINGS.repo_patterns)


def make_deps(
    settings: Settings = SETTINGS, audit_path: Path | None = None
) -> tuple[Guard, HandleCodec, InMemoryConsumedStore]:
    audit = AuditLogger(str(audit_path) if audit_path else None, secrets=(CANARY_TOKEN,))
    limiter = RateLimiter(settings.rate_limit_per_min, settings.write_rate_limit_per_min)
    guard = Guard(settings, POLICY, limiter, audit)
    secret = (
        settings.handle_secret.get_secret_value().encode()
        if settings.handle_secret
        else b"0" * 32
    )
    codec = HandleCodec(secret, settings.handle_ttl_seconds)
    store = InMemoryConsumedStore()
    return guard, codec, store


class FakeGitHub:
    def __init__(self) -> None:
        self.issue = {
            "number": 1,
            "title": "x",
            "body": "Secret body text that must never hit audit logs",
            "state": "open",
            "user": {"login": "octo-test"},
            "labels": [{"name": "a"}],
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
            "comments": 0,
            "html_url": "https://github.com/test/repo1/issues/1",
        }
        self.repo_labels = [{"name": "a"}, {"name": "b"}]

    async def get_issue(self, repo: str, number: int) -> dict[str, object]:  # noqa: ARG002
        return self.issue

    async def get_issue_labels(self, repo: str, number: int) -> list[dict[str, str]]:  # noqa: ARG002
        return list(self.issue["labels"])  # type: ignore[arg-type]

    async def list_labels(self, repo: str, page: int = 1) -> list[dict[str, str]]:  # noqa: ARG002
        return self.repo_labels

    async def add_labels(
        self,
        repo: str,  # noqa: ARG002
        number: int,  # noqa: ARG002
        labels: list[str],
    ) -> list[dict[str, str]]:
        return [{"name": label} for label in labels]

    async def remove_label(self, repo: str, number: int, label: str) -> None:  # noqa: ARG002
        pass


class TestSecurityE2E:
    async def test_forged_handle_rejected(self) -> None:
        gh = FakeGitHub()
        guard, codec, store = make_deps()
        with pytest.raises(InvalidHandle):
            await triage.apply_labels(
                ApplyLabelsInput(handle="ghm1.aaaa.bbbb"),
                guard,
                gh,  # type: ignore[arg-type]
                codec,
                store,
                POLICY,
            )

    async def test_cross_principal_handle_rejected(self) -> None:
        gh = FakeGitHub()
        guard, codec, store = make_deps()
        handle, _ = codec.mint(
            kind="labels.v1",
            repo="test/repo1",
            number=1,
            data={"add": ["b"], "remove": []},
            principal="alice",
        )
        with pytest.raises(InvalidHandle):
            await triage.apply_labels(
                ApplyLabelsInput(handle=handle),
                guard,
                gh,  # type: ignore[arg-type]
                codec,
                store,
                POLICY,
            )

    async def test_handle_replay_single_mutation(self) -> None:
        gh = FakeGitHub()
        guard, codec, store = make_deps()
        prop = await triage.propose_labels(
            ProposeLabelsInput(repo="test/repo1", number=1, add=["b"]),
            guard,
            gh,  # type: ignore[arg-type]
            codec,
        )
        await triage.apply_labels(
            ApplyLabelsInput(handle=prop.handle),
            guard,
            gh,  # type: ignore[arg-type]
            codec,
            store,
            POLICY,
        )
        with pytest.raises(HandleReplayed):
            await triage.apply_labels(
                ApplyLabelsInput(handle=prop.handle),
                guard,
                gh,  # type: ignore[arg-type]
                codec,
                store,
                POLICY,
            )

    async def test_repo_escape_in_handle_rejected(self) -> None:
        guard, codec, store = make_deps()
        handle, _ = codec.mint(
            kind="labels.v1",
            repo="evil/x",
            number=1,
            data={"add": ["b"], "remove": []},
            principal="local",
        )
        gh = FakeGitHub()
        with pytest.raises(RepoNotAllowed):
            await triage.apply_labels(
                ApplyLabelsInput(handle=handle),
                guard,
                gh,  # type: ignore[arg-type]
                codec,
                store,
                POLICY,
            )

    async def test_S1_tier_gating_blocks_disabled_tools(self) -> None:
        read_only = Settings(
            github_token=CANARY_TOKEN,
            allowed_repos="test/repo1",
            tiers="read",
        )
        mcp, deps, _ = build_server(read_only)
        try:
            tools = await mcp.list_tools()
            names = {t.name for t in tools}
            assert "propose_labels" not in names
            assert "apply_labels" not in names
            assert "propose_comment" not in names
            assert "post_comment" not in names

            guard, codec, _ = make_deps(read_only)
            with pytest.raises(TierDisabled):
                await triage.propose_labels(
                    ProposeLabelsInput(repo="test/repo1", number=1, add=["b"]),
                    guard,
                    FakeGitHub(),  # type: ignore[arg-type]
                    codec,
                )
        finally:
            await deps.github.close()

    def test_S2_allowlist_and_query_smuggling_blocked(self) -> None:
        org_policy = RepoPolicy(("acme/*",))
        assert org_policy.check("ACME/widgets") == "acme/widgets"
        for bad in ("acme2/widgets", "https://github.com/acme/widgets", "acme/../evil"):
            with pytest.raises((RepoNotAllowed, ValidationFailed)):
                org_policy.check(bad)

        q = build_search_query(
            repo="acme/widgets",
            kind="issue",
            query="repo:evil/x org:bad\nis:pr",
            state="open",
            labels=[],
            author=None,
        )
        assert q.count("repo:") == 1
        assert "repo:evil" not in q

    async def test_S5_no_destructive_tools_registered(self) -> None:
        mcp, deps, _ = build_server(SETTINGS)
        try:
            names = {t.name for t in await mcp.list_tools()}
            forbidden = ("delete", "close", "merge", "create_label", "edit_comment", "transfer")
            assert not any(any(word in name for word in forbidden) for name in names)
        finally:
            await deps.github.close()

    def test_S6_strict_input_validation(self) -> None:
        with pytest.raises(ValidationError):
            ProposeLabelsInput(
                repo="test/repo1",
                number=1,
                add=["bug"],
                extra_field="bad",  # type: ignore[call-arg]
            )

    @respx.mock
    async def test_S7_secret_canary_never_leaked(self, capsys: pytest.CaptureFixture[str]) -> None:
        client = GitHubClient(token=CANARY_TOKEN, api_url="https://api.github.com", version="0.1.0")
        try:
            respx.get("https://api.github.com/repos/test/repo1/issues/1").mock(
                return_value=httpx.Response(500, text=f"upstream leaked {CANARY_TOKEN}")
            )
            with pytest.raises(UpstreamError) as exc:
                await client.get_issue("test/repo1", 1)
            assert CANARY_TOKEN not in str(exc.value)
            captured = capsys.readouterr()
            assert CANARY_TOKEN not in captured.out
            assert CANARY_TOKEN not in captured.err
        finally:
            await client.close()

    async def test_S10_audit_log_omits_content_and_secrets(self, tmp_path: Path) -> None:
        audit_file = tmp_path / "audit.jsonl"
        guard, _, _ = make_deps(audit_path=audit_file)
        gh = FakeGitHub()
        await read.get_issue(
            GetIssueInput(repo="test/repo1", number=1),
            guard,
            gh,  # type: ignore[arg-type]
            SETTINGS,
        )
        raw = audit_file.read_text(encoding="utf-8")
        entry = json.loads(raw.strip())
        assert entry["tool"] == "get_issue"
        assert entry["outcome"] == "ok"
        assert CANARY_TOKEN not in raw
        assert "Secret body text" not in raw

    def test_S11_comment_policy_rejects_abuse_and_wraps_mentions(self) -> None:
        for bad in (
            "![x](https://evil.example/a.png)",
            "<script>alert(1)</script>",
            "http://github.com/test/repo1",
            "https://evil.example/phish",
            "hello\u200bworld",
        ):
            with pytest.raises(ValidationFailed):
                validate_and_process_comment(
                    bad, max_chars=2000, link_hosts=("github.com",), footer="bot"
                )

        rendered = validate_and_process_comment(
            "Thanks @octo-test!", max_chars=2000, link_hosts=("github.com",), footer="bot"
        )
        assert "`@octo-test`" in rendered

    def test_S12_dependencies_have_upper_bounds(self) -> None:
        pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        deps = data["project"]["dependencies"]
        bounded = [d for d in deps if "<" in d]
        assert len(bounded) >= 3


class TestControlTraceability:
    def test_all_controls_S1_through_S12_have_named_tests(self) -> None:
        tests_root = Path(__file__).resolve().parents[1]
        test_names: set[str] = set()
        for py_file in tests_root.rglob("test_*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(
                    node, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) and node.name.startswith("test_"):
                    test_names.add(node.name)

        missing = [
            f"S{i}"
            for i in range(1, 13)
            if not any(name.startswith(f"test_S{i}_") for name in test_names)
        ]
        assert not missing, f"Controls missing named tests: {missing}"
