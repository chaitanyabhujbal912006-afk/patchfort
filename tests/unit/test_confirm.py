"""Tests for elicitation-based confirmation and HandleCodec.decode."""

from __future__ import annotations

import pytest
from mcp.server.elicitation import AcceptedElicitation, CancelledElicitation, DeclinedElicitation

from patchfort.allowlist import RepoPolicy
from patchfort.audit import AuditLogger
from patchfort.config import Settings
from patchfort.confirm import (
    Confirm,
    ConfirmationCancelledError,
    ConfirmationDeclinedError,
    ConfirmationError,
    ConfirmationResult,
    confirm_action,
    ensure_confirmed,
    format_comment_confirmation,
    format_labels_confirmation,
)
from patchfort.errors import HandleExpired, InvalidHandle
from patchfort.guard import Guard
from patchfort.handles import HandleCodec, InMemoryConsumedStore
from patchfort.models import (
    ApplyLabelsInput,
    PostCommentInput,
    ProposeCommentInput,
    ProposeLabelsInput,
)
from patchfort.ratelimit import RateLimiter
from patchfort.server import build_server
from patchfort.tools import triage, write

SETTINGS = Settings(
    github_token="ghp_test1234567890123456789012345678901234",
    allowed_repos="test/repo1",
    tiers="read,triage,write",
    handle_secret="0" * 64,
)
POLICY = RepoPolicy(SETTINGS.repo_patterns)


class _FakeGitHub:
    def __init__(self) -> None:
        self.issue = {"number": 1, "title": "Bug", "labels": [{"name": "bug"}]}
        self.repo_labels = [{"name": "bug"}, {"name": "enhancement"}]
        self.added: list[str] | None = None
        self.posted: str | None = None

    async def get_issue(self, repo: str, number: int) -> dict[str, object]:  # noqa: ARG002
        return self.issue

    async def get_issue_labels(self, repo: str, number: int) -> list[dict[str, str]]:  # noqa: ARG002
        return list(self.issue["labels"])  # type: ignore[arg-type]

    async def list_labels(self, repo: str, page: int = 1) -> list[dict[str, str]]:  # noqa: ARG002
        return self.repo_labels

    async def add_labels(
        self,
        _repo: str,
        _number: int,
        labels: list[str],  # noqa: ARG002
    ) -> list[dict[str, str]]:
        self.added = labels
        return [{"name": label} for label in labels]

    async def remove_label(self, repo: str, number: int, label: str) -> None:  # noqa: ARG002
        pass

    async def create_comment(
        self,
        _repo: str,
        _number: int,
        body: str,  # noqa: ARG002
    ) -> dict[str, object]:
        self.posted = body
        return {"id": 7, "html_url": "https://github.com/test/repo1/issues/1#comment-7"}


def _make_deps() -> tuple[Guard, HandleCodec, InMemoryConsumedStore]:
    guard = Guard(
        SETTINGS,
        POLICY,
        RateLimiter(SETTINGS.rate_limit_per_min, SETTINGS.write_rate_limit_per_min),
        AuditLogger(None, secrets=()),
    )
    codec = HandleCodec(b"0" * 64, 600)
    return guard, codec, InMemoryConsumedStore()


class TestConfirmHelpers:
    async def test_confirm_action_builds_elicit(self) -> None:
        elicit = await confirm_action("Proceed?")
        assert elicit.message == "Proceed?"
        assert elicit.schema is Confirm

    def test_formatters(self) -> None:
        msg = format_labels_confirmation("a/b", 5, ["bug"], ["wontfix"])
        assert "a/b#5" in msg
        assert "add: bug" in msg
        assert "remove: wontfix" in msg

        long_body = "x" * 250
        cmsg = format_comment_confirmation("a/b", 5, long_body)
        assert "a/b#5" in cmsg
        assert cmsg.endswith("...")

    def test_ensure_confirmed_branches(self) -> None:
        ensure_confirmed(None, "act")
        ensure_confirmed(AcceptedElicitation(data=Confirm(ok=True)), "act")

        with pytest.raises(ConfirmationDeclinedError) as exc:
            ensure_confirmed(AcceptedElicitation(data=Confirm(ok=False)), "act")
        assert exc.value.code == "CONFIRMATION_DECLINED"

        with pytest.raises(ConfirmationDeclinedError):
            ensure_confirmed(DeclinedElicitation(), "act")

        with pytest.raises(ConfirmationCancelledError) as exc2:
            ensure_confirmed(CancelledElicitation(), "act")
        assert exc2.value.code == "CONFIRMATION_CANCELLED"

    def test_confirmation_result_wrapper(self) -> None:
        ConfirmationResult(accepted=AcceptedElicitation(data=Confirm(ok=True))).assert_confirmed()
        with pytest.raises(ConfirmationDeclinedError):
            ConfirmationResult(declined=DeclinedElicitation()).assert_confirmed()
        with pytest.raises(ConfirmationCancelledError):
            ConfirmationResult(cancelled=CancelledElicitation()).assert_confirmed()
        with pytest.raises(ConfirmationError):
            ConfirmationResult().assert_confirmed()


class TestHandleDecodeAndElicitationTools:
    def test_handle_decode_checks(self) -> None:
        codec = HandleCodec(b"0" * 64, 600, clock=lambda: 100.0)
        handle, _ = codec.mint(
            kind="labels.v1",
            repo="test/repo1",
            number=1,
            data={"add": ["bug"], "remove": []},
            principal="alice",
        )
        payload = codec.decode(handle, expected_kind="labels.v1")
        assert payload.principal == "alice"

        with pytest.raises(InvalidHandle):
            codec.decode(handle, expected_kind="comment.v1")
        with pytest.raises(InvalidHandle):
            codec.decode("bad.handle.sig", expected_kind="labels.v1")

        expired_codec = HandleCodec(b"0" * 64, 600, clock=lambda: 1000.0)
        with pytest.raises(HandleExpired):
            expired_codec.decode(handle, expected_kind="labels.v1")

    async def test_triage_and_write_respect_confirmation_result(self) -> None:
        gh = _FakeGitHub()
        guard, codec, store = _make_deps()

        prop_lbl = await triage.propose_labels(
            ProposeLabelsInput(repo="test/repo1", number=1, add=["enhancement"]),
            guard,
            gh,  # type: ignore[arg-type]
            codec,
        )
        with pytest.raises(ConfirmationDeclinedError):
            await triage.apply_labels(
                ApplyLabelsInput(handle=prop_lbl.handle),
                guard,
                gh,  # type: ignore[arg-type]
                codec,
                store,
                POLICY,
                confirm=DeclinedElicitation(),
            )
        assert gh.added is None

        out_lbl = await triage.apply_labels(
            ApplyLabelsInput(handle=prop_lbl.handle),
            guard,
            gh,  # type: ignore[arg-type]
            codec,
            store,
            POLICY,
            confirm=AcceptedElicitation(data=Confirm(ok=True)),
        )
        assert out_lbl.repo == "test/repo1"
        assert gh.added == ["enhancement"]

        prop_cmt = await write.propose_comment(
            ProposeCommentInput(repo="test/repo1", number=1, body="Hello"),
            guard,
            gh,  # type: ignore[arg-type]
            codec,
            SETTINGS,
        )
        with pytest.raises(ConfirmationCancelledError):
            await write.post_comment(
                PostCommentInput(handle=prop_cmt.handle),
                guard,
                gh,  # type: ignore[arg-type]
                codec,
                store,
                POLICY,
                confirm=CancelledElicitation(),
            )
        assert gh.posted is None

        out_cmt = await write.post_comment(
            PostCommentInput(handle=prop_cmt.handle),
            guard,
            gh,  # type: ignore[arg-type]
            codec,
            store,
            POLICY,
            confirm=AcceptedElicitation(data=Confirm(ok=True)),
        )
        assert out_cmt.comment_id == 7

    async def test_server_registers_elicitation_resolvers_when_enabled(self) -> None:
        elicit_settings = Settings(
            github_token="ghp_test1234567890123456789012345678901234",
            allowed_repos="test/repo1",
            tiers="read,triage,write",
            handle_secret="0" * 64,
            require_elicitation=True,
        )
        mcp, deps, _ = build_server(elicit_settings)
        try:
            tools = {t.name for t in await mcp.list_tools()}
            assert "apply_labels" in tools
            assert "post_comment" in tools
            apply_tool = mcp._tool_manager.get_tool("apply_labels")
            post_tool = mcp._tool_manager.get_tool("post_comment")
            assert apply_tool is not None and "confirm" in apply_tool.resolved_params
            assert post_tool is not None and "confirm" in post_tool.resolved_params
        finally:
            await deps.github.close()
