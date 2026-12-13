"""Write-tier tools (require GHTRIAGE_TIERS to include 'write').

These tools allow proposing and posting comments on issues and PRs.
Uses two-step propose→commit workflow with signed handles.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from mcp.server.elicitation import ElicitationResult

from ..comment_policy import validate_and_process_comment
from ..config import Tier
from ..confirm import Confirm, ensure_confirmed
from ..errors import HandleReplayed
from ..models import (
    CommentPreview,
    PostCommentInput,
    PostCommentOutput,
    ProposeCommentInput,
    ProposeCommentOutput,
)

if TYPE_CHECKING:
    from ..config import Settings
    from ..github import GitHubClient
    from ..guard import Guard
    from ..handles import ConsumedStore, HandleCodec


async def propose_comment(
    inp: ProposeCommentInput,
    guard: Guard,
    github: GitHubClient,
    codec: HandleCodec,
    settings: Settings,
    principal: str = "local",
) -> ProposeCommentOutput:
    """Propose a comment (no mutation).

    Validates comment content and mints a handle for use with post_comment.
    """

    async def work(repo: str | None) -> ProposeCommentOutput:
        assert repo is not None

        # Validate and process comment body
        processed_body = validate_and_process_comment(
            inp.body,
            max_chars=settings.max_comment_chars,
            link_hosts=settings.link_hosts,
            footer=settings.comment_footer,
        )

        # Get issue/PR title for context
        await github.get_issue(repo, inp.number)

        # Mint handle with the processed body
        handle, payload = codec.mint(
            kind="comment.v1",
            repo=repo,
            number=inp.number,
            data={"body": processed_body},
            principal=principal,
        )

        # Format expiry
        exp_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(payload.exp))

        return ProposeCommentOutput(
            handle=handle,
            expires_at=exp_iso,
            preview=CommentPreview(
                repo=repo,
                number=inp.number,
                rendered_body=processed_body,
            ),
        )

    return await guard.run(
        tool="propose_comment",
        tier=Tier.WRITE,
        principal=principal,
        repo=inp.repo,
        number=inp.number,
        fn=work,
    )


async def post_comment(
    inp: PostCommentInput,
    guard: Guard,
    github: GitHubClient,
    codec: HandleCodec,
    consumed: ConsumedStore,
    policy: Any,  # RepoPolicy
    principal: str = "local",
    confirm: ElicitationResult[Confirm] | None = None,
) -> PostCommentOutput:
    """Post a comment using a handle (mutation).

    Verifies and consumes the handle, then posts the comment.
    """

    async def work(_repo: str | None) -> PostCommentOutput:
        # Verify handle
        payload = codec.verify(inp.handle, expected_kind="comment.v1", principal=principal)

        # Check confirmation result when elicitation is active
        ensure_confirmed(confirm, "post comment")

        # Re-check repo allowlist from handle
        repo = policy.check(payload.repo)

        # Consume handle (single-use)
        first_use = await consumed.consume(payload.jti, payload.exp)
        if not first_use:
            raise HandleReplayed(
                "Handle already used. The comment may have already been posted. "
                "Call propose_comment again if you need to post another comment."
            )

        # Post comment
        try:
            result = await github.create_comment(repo, payload.number, payload.data["body"])

            return PostCommentOutput(
                comment_url=result.get("html_url", ""),
                comment_id=result.get("id", 0),
            )
        except Exception:
            # Handle was consumed, but operation failed
            # User must propose again
            raise

    return await guard.run(
        tool="post_comment",
        tier=Tier.WRITE,
        principal=principal,
        repo=None,  # Encoded in handle
        number=None,  # Encoded in handle
        fn=work,
    )
