"""Tests for triage-tier tools (propose_labels / apply_labels)."""

from __future__ import annotations

import pytest

from patchfort.allowlist import RepoPolicy
from patchfort.audit import AuditLogger
from patchfort.config import Settings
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
        self.issue = {"number": 1, "title": "Bug", "labels": [{"name": "needs-triage"}]}
        self.repo_labels = [{"name": "bug"}, {"name": "needs-triage"}]
        self.added = None
        self.removed = []

    async def get_issue(self, repo, number):  # noqa: ARG002
        return self.issue

    async def get_issue_labels(self, repo, number):  # noqa: ARG002
        return list(self.issue["labels"])

    async def list_labels(self, repo, page=1):  # noqa: ARG002
        return self.repo_labels

    async def add_labels(self, repo, number, labels):  # noqa: ARG002
        self.added = labels
        return [{"name": label} for label in labels]

    async def remove_label(self, repo, number, label):  # noqa: ARG002
        self.removed.append(label)


@pytest.fixture
def gh():
    return FakeGitHub()


class TestProposeLabels:
    async def test_mints_handle_and_preview(self, gh):
        guard, codec, store = make_deps()
        out = await triage.propose_labels(
            ProposeLabelsInput(repo="test/repo1", number=1, add=["bug"], remove=["needs-triage"]),
            guard,
            gh,
            codec,
        )
        assert out.handle.startswith("ghm1.")
        assert out.preview.will_add == ["bug"]
        assert out.preview.will_remove == ["needs-triage"]
        assert out.preview.current_labels == ["needs-triage"]

    async def test_unknown_label_rejected(self, gh):
        from patchfort.errors import ValidationFailed

        guard, codec, store = make_deps()
        gh.repo_labels = [{"name": "bug"}]
        with pytest.raises(ValidationFailed):
            await triage.propose_labels(
                ProposeLabelsInput(repo="test/repo1", number=1, add=["nonexistent"]),
                guard,
                gh,
                codec,
            )

    async def test_repo_not_allowed(self, gh):
        from patchfort.errors import RepoNotAllowed

        guard, codec, store = make_deps()
        with pytest.raises(RepoNotAllowed):
            await triage.propose_labels(
                ProposeLabelsInput(repo="evil/x", number=1, add=["bug"]),
                guard,
                gh,
                codec,
            )


class TestApplyLabels:
    async def test_applies_and_consumes(self, gh):
        guard, codec, store = make_deps()
        prop = await triage.propose_labels(
            ProposeLabelsInput(repo="test/repo1", number=1, add=["bug"], remove=["needs-triage"]),
            guard,
            gh,
            codec,
        )
        out = await triage.apply_labels(
            ApplyLabelsInput(handle=prop.handle), guard, gh, codec, store, POLICY
        )
        assert gh.added == ["bug"]
        assert "needs-triage" in gh.removed
        assert out.repo == "test/repo1"

    async def test_replay_rejected(self, gh):
        from patchfort.errors import HandleReplayed

        guard, codec, store = make_deps()
        prop = await triage.propose_labels(
            ProposeLabelsInput(repo="test/repo1", number=1, add=["bug"]),
            guard,
            gh,
            codec,
        )
        await triage.apply_labels(
            ApplyLabelsInput(handle=prop.handle), guard, gh, codec, store, POLICY
        )
        with pytest.raises(HandleReplayed):
            await triage.apply_labels(
                ApplyLabelsInput(handle=prop.handle), guard, gh, codec, store, POLICY
            )

    async def test_expired_handle(self, gh):
        from patchfort.errors import HandleExpired

        guard, codec, store = make_deps()
        c2 = HandleCodec(SETTINGS.handle_secret.get_secret_value().encode(), 1, clock=lambda: 0.0)
        prop = await triage.propose_labels(
            ProposeLabelsInput(repo="test/repo1", number=1, add=["bug"]),
            guard,
            gh,
            c2,
        )
        with pytest.raises(HandleExpired):
            await triage.apply_labels(
                ApplyLabelsInput(handle=prop.handle), guard, gh, codec, store, POLICY
            )
