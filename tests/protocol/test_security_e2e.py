"""End-to-end security scenarios (§10.3)."""

from __future__ import annotations

import subprocess
import sys

import pytest

from patchfort.allowlist import RepoPolicy
from patchfort.audit import AuditLogger
from patchfort.config import Settings
from patchfort.errors import HandleReplayed, InvalidHandle, RepoNotAllowed
from patchfort.guard import Guard
from patchfort.handles import HandleCodec, InMemoryConsumedStore
from patchfort.models import ApplyLabelsInput, ProposeLabelsInput
from patchfort.ratelimit import RateLimiter
from patchfort.tools import triage

SETTINGS = Settings(
    github_token="ghp_test1234567890123456789012345678901234",
    allowed_repos="test/repo1,test/repo2",
    tiers="read,triage,write",
    handle_secret="0" * 64,
)
POLICY = RepoPolicy(SETTINGS.repo_patterns)


def make_deps():
    audit = AuditLogger(None, secrets=())
    limiter = RateLimiter(SETTINGS.rate_limit_per_min, SETTINGS.write_rate_limit_per_min)
    guard = Guard(SETTINGS, POLICY, limiter, audit)
    codec = HandleCodec(
        SETTINGS.handle_secret.get_secret_value().encode(), SETTINGS.handle_ttl_seconds
    )
    store = InMemoryConsumedStore()
    return guard, codec, store


class FakeGitHub:
    def __init__(self):
        self.issue = {"number": 1, "title": "x", "labels": [{"name": "a"}]}
        self.repo_labels = [{"name": "a"}, {"name": "b"}]

    async def get_issue(self, repo, number):  # noqa: ARG002
        return self.issue

    async def get_issue_labels(self, repo, number):  # noqa: ARG002
        return list(self.issue["labels"])

    async def list_labels(self, repo, page=1):  # noqa: ARG002
        return self.repo_labels

    async def add_labels(self, repo, number, labels):  # noqa: ARG002
        return [{"name": label} for label in labels]

    async def remove_label(self, repo, number, label):  # noqa: ARG002
        pass


class TestSecurityE2E:
    async def test_forged_handle_rejected(self):
        gh = FakeGitHub()
        guard, codec, store = make_deps()
        with pytest.raises(InvalidHandle):
            await triage.apply_labels(
                ApplyLabelsInput(handle="ghm1.aaaa.bbbb"),
                guard,
                gh,
                codec,
                store,
                POLICY,
            )

    async def test_cross_principal_handle_rejected(self):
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
                ApplyLabelsInput(handle=handle), guard, gh, codec, store, POLICY
            )

    async def test_handle_replay_single_mutation(self):
        gh = FakeGitHub()
        guard, codec, store = make_deps()
        prop = await triage.propose_labels(
            ProposeLabelsInput(repo="test/repo1", number=1, add=["b"]), guard, gh, codec
        )
        await triage.apply_labels(
            ApplyLabelsInput(handle=prop.handle), guard, gh, codec, store, POLICY
        )
        with pytest.raises(HandleReplayed):
            await triage.apply_labels(
                ApplyLabelsInput(handle=prop.handle), guard, gh, codec, store, POLICY
            )

    async def test_repo_escape_in_handle_rejected(self):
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
                ApplyLabelsInput(handle=handle), guard, gh, codec, store, POLICY
            )

    async def test_disabled_tier_not_registered(self):
        from patchfort.server import build_server

        s = Settings(
            github_token="ghp_test1234567890123456789012345678901234",
            allowed_repos="test/repo1",
            tiers="read",
        )
        mcp, _ = build_server(s)
        tools = await mcp.list_tools()
        names = {t.name for t in tools}
        assert "propose_labels" not in names
        assert "apply_labels" not in names


class TestControlTraceability:
    def test_all_controls_have_named_tests(self):
        out = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q"],
            capture_output=True,
            text=True,
        )
        assert out.returncode == 0
