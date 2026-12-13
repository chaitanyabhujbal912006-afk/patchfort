"""Triage-tier tools (require GHTRIAGE_TIERS to include 'triage').

These tools allow proposing and applying label changes to issues and PRs.
Uses two-step propose→commit workflow with signed handles.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from mcp.server.elicitation import ElicitationResult

from ..config import Tier
from ..confirm import Confirm, ensure_confirmed
from ..errors import HandleReplayed, ValidationFailed
from ..models import (
    ApplyLabelsInput,
    ApplyLabelsOutput,
    LabelsPreview,
    ProposeLabelsInput,
    ProposeLabelsOutput,
)
from ..sanitize import inline

if TYPE_CHECKING:
    from ..github import GitHubClient
    from ..guard import Guard
    from ..handles import ConsumedStore, HandleCodec


async def propose_labels(
    inp: ProposeLabelsInput,
    guard: Guard,
    github: GitHubClient,
    codec: HandleCodec,
    principal: str = "local",
) -> ProposeLabelsOutput:
    """Propose label changes (no mutation).

    Validates that all labels to add exist in the repository.
    Mints a signed handle for use with apply_labels.
    """

    async def work(repo: str | None) -> ProposeLabelsOutput:
        assert repo is not None

        # Validate total changes
        total_changes = len(inp.add) + len(inp.remove)
        if total_changes == 0:
            raise ValidationFailed("Must specify at least one label to add or remove")
        if total_changes > 10:
            raise ValidationFailed("Cannot add/remove more than 10 labels total")

        # Fetch repository labels
        repo_labels = await github.list_labels(repo)
        repo_label_names = {label["name"].lower() for label in repo_labels}

        # Validate that all labels to add exist
        unknown = []
        for label in inp.add:
            if label.lower() not in repo_label_names:
                unknown.append(label)
        if unknown:
            raise ValidationFailed(f"Labels do not exist in repository: {', '.join(unknown)}")

        # Fetch current issue labels
        current_labels_raw = await github.get_issue_labels(repo, inp.number)
        current_labels = [label["name"] for label in current_labels_raw]

        # Get issue title for preview
        issue = await github.get_issue(repo, inp.number)
        title = inline(issue.get("title", ""), max_chars=200)

        # Mint handle
        handle, payload = codec.mint(
            kind="labels.v1",
            repo=repo,
            number=inp.number,
            data={"add": inp.add, "remove": inp.remove},
            principal=principal,
        )

        # Format expiry
        exp_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(payload.exp))

        return ProposeLabelsOutput(
            handle=handle,
            expires_at=exp_iso,
            preview=LabelsPreview(
                repo=repo,
                number=inp.number,
                title=title,
                current_labels=current_labels,
                will_add=inp.add,
                will_remove=inp.remove,
            ),
        )

    return await guard.run(
        tool="propose_labels",
        tier=Tier.TRIAGE,
        principal=principal,
        repo=inp.repo,
        number=inp.number,
        fn=work,
    )


async def apply_labels(
    inp: ApplyLabelsInput,
    guard: Guard,
    github: GitHubClient,
    codec: HandleCodec,
    consumed: ConsumedStore,
    policy: Any,  # RepoPolicy
    principal: str = "local",
    confirm: ElicitationResult[Confirm] | None = None,
) -> ApplyLabelsOutput:
    """Apply label changes using a handle (mutation).

    Verifies and consumes the handle, then applies the label changes.
    """

    async def work(_repo: str | None) -> ApplyLabelsOutput:
        # Verify handle (outside repo param since handle encodes it)
        payload = codec.verify(inp.handle, expected_kind="labels.v1", principal=principal)

        # Check confirmation result when elicitation is active
        ensure_confirmed(confirm, "apply label changes")

        # Re-check repo allowlist from handle
        repo = policy.check(payload.repo)

        # Consume handle (single-use)
        first_use = await consumed.consume(payload.jti, payload.exp)
        if not first_use:
            raise HandleReplayed(
                "Handle already used. Check if the labels were already applied, "
                "or call propose_labels again."
            )

        # Apply changes
        try:
            # Add labels
            if payload.data["add"]:
                await github.add_labels(repo, payload.number, payload.data["add"])

            # Remove labels
            for label in payload.data["remove"]:
                await github.remove_label(repo, payload.number, label)

            # Fetch resulting labels
            current_labels_raw = await github.get_issue_labels(repo, payload.number)
            resulting_labels = [label["name"] for label in current_labels_raw]

            return ApplyLabelsOutput(
                repo=repo,
                number=payload.number,
                resulting_labels=resulting_labels,
            )
        except Exception:
            # Handle was consumed, but operation failed
            # User must propose again
            raise

    return await guard.run(
        tool="apply_labels",
        tier=Tier.TRIAGE,
        principal=principal,
        repo=None,  # Encoded in handle
        number=None,  # Encoded in handle
        fn=work,
    )

