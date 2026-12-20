"""Tests for write-tier tools (propose_comment / post_comment)."""

from __future__ import annotations

import pytest

from patchfort.allowlist import RepoPolicy
from patchfort.audit import AuditLogger
from patchfort.config import Settings
from patchfort.guard import Guard
from patchfort.handles import HandleCodec, InMemoryConsumedStore
from patchfort.models import PostCommentInput, ProposeCommentInput
from patchfort.ratelimit import RateLimiter
from patchfort.tools import write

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
        self.issue = {"number": 1, "title": "Bug"}
        self.created = None

    async def get_issue(self, repo, number):  # noqa: ARG002
        return self.issue

    async def create_comment(self, repo, number, body):  # noqa: ARG002
        self.created = body
        return {"id": 42, "html_url": "https://github.com/test/repo1/issues/1#comment-42"}


@pytest.fixture
def gh():
    return FakeGitHub()


class TestProposeComment:
    async def test_validates_and_mints_handle(self, gh):
        guard, codec, store = make_deps()
        out = await write.propose_comment(
            ProposeCommentInput(repo="test/repo1", number=1, body="Looks good."),
            guard,
            gh,
            codec,
            SETTINGS,
        )
        assert out.handle.startswith("ghm1.")
        assert "Looks good." in out.preview.rendered_body
        assert SETTINGS.comment_footer in out.preview.rendered_body

    async def test_invalid_comment_rejected(self, gh):
        from patchfort.errors import ValidationFailed

        guard, codec, store = make_deps()
        with pytest.raises(ValidationFailed):
            await write.propose_comment(
                ProposeCommentInput(repo="test/repo1", number=1, body=""),
                guard,
                gh,
                codec,
                SETTINGS,
            )

    async def test_repo_not_allowed(self, gh):
        from patchfort.errors import RepoNotAllowed

        guard, codec, store = make_deps()
        with pytest.raises(RepoNotAllowed):
            await write.propose_comment(
                ProposeCommentInput(repo="evil/x", number=1, body="hi"),
                guard,
                gh,
                codec,
                SETTINGS,
            )


class TestPostComment:
    async def test_posts_and_consumes(self, gh):
        guard, codec, store = make_deps()
        prop = await write.propose_comment(
            ProposeCommentInput(repo="test/repo1", number=1, body="Looks good."),
            guard,
            gh,
            codec,
            SETTINGS,
        )
        out = await write.post_comment(
            PostCommentInput(handle=prop.handle),
            guard,
            gh,
            codec,
            store,
            POLICY,
        )
        assert out.comment_id == 42
        assert gh.created is not None

    async def test_replay_rejected(self, gh):
        from patchfort.errors import HandleReplayed

        guard, codec, store = make_deps()
        prop = await write.propose_comment(
            ProposeCommentInput(repo="test/repo1", number=1, body="Looks good."),
            guard,
            gh,
            codec,
            SETTINGS,
        )
        await write.post_comment(
            PostCommentInput(handle=prop.handle), guard, gh, codec, store, POLICY
        )
        with pytest.raises(HandleReplayed):
            await write.post_comment(
                PostCommentInput(handle=prop.handle), guard, gh, codec, store, POLICY
            )
