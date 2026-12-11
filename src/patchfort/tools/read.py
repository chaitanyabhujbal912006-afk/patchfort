"""Read-tier tools (always enabled).

These tools allow reading GitHub issues, PRs, labels, and searching.
They never mutate state.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .. import __version__
from ..config import Tier
from ..models import (
    GetIssueInput,
    GetPrDiffInput,
    GetPullRequestInput,
    IssueDetail,
    IssueSummary,
    LabelsOutput,
    ListLabelsInput,
    ListPrFilesInput,
    PolicyInfo,
    PrDiffOutput,
    PrFilesOutput,
    PullRequestDetail,
    SearchIssuesInput,
    SearchIssuesOutput,
)
from ..sanitize import NOTICE, clean, inline, wrap

if TYPE_CHECKING:
    from ..config import Settings
    from ..github import GitHubClient
    from ..guard import Guard


async def get_policy(
    settings: Settings, guard: Guard, principal: str = "local"
) -> PolicyInfo:
    """Get server policy and capabilities.

    This tool helps the model understand what the server can do.
    """

    async def work(_repo: str | None) -> PolicyInfo:
        return PolicyInfo(
            name="patchfort",
            version=__version__,
            spec_revisions=["2026-07-28"],
            enabled_tiers=[str(t) for t in sorted(settings.tier_set)],
            allowed_repos=list(settings.repo_patterns),
            handle_ttl_seconds=settings.handle_ttl_seconds,
            max_output_chars=settings.max_output_chars,
            max_diff_chars=settings.max_diff_chars,
            max_comment_chars=settings.max_comment_chars,
            rate_limit_per_min=settings.rate_limit_per_min,
            write_rate_limit_per_min=settings.write_rate_limit_per_min,
        )

    return await guard.run(
        tool="get_policy",
        tier=Tier.READ,
        principal=principal,
        repo=None,
        number=None,
        fn=work,
    )


async def list_labels(
    inp: ListLabelsInput, guard: Guard, github: GitHubClient, principal: str = "local"
) -> LabelsOutput:
    """List labels available in a repository."""

    async def work(repo: str | None) -> LabelsOutput:
        assert repo is not None
        raw_labels = await github.list_labels(repo, page=inp.page)

        from ..models import Label
        labels = [
            Label(
                name=inline(label.get("name", ""), max_chars=100),
                description=inline(label.get("description", ""), max_chars=200)
                if label.get("description")
                else None,
                color=label.get("color", ""),
            )
            for label in raw_labels
        ]

        return LabelsOutput(labels=labels, has_more=len(raw_labels) == 100)

    return await guard.run(
        tool="list_labels",
        tier=Tier.READ,
        principal=principal,
        repo=inp.repo,
        number=None,
        fn=work,
    )


async def search_issues(
    inp: SearchIssuesInput,
    guard: Guard,
    github: GitHubClient,
    settings: Settings,  # noqa: ARG001
    principal: str = "local",
) -> SearchIssuesOutput:
    """Search issues or pull requests."""
    from ..github import build_search_query

    async def work(repo: str | None) -> SearchIssuesOutput:
        assert repo is not None

        query = build_search_query(
            repo=repo,
            kind=inp.kind,
            query=inp.query,
            state=inp.state,
            labels=inp.labels,
            author=inp.author,
        )

        result = await github.search_issues(query, page=inp.page, per_page=inp.per_page)

        items = []
        for item in result.get("items", []):
            items.append(
                IssueSummary(
                    number=item["number"],
                    title=inline(item.get("title", ""), max_chars=200),
                    state=item.get("state", ""),
                    author=item.get("user", {}).get("login", "unknown"),
                    labels=[inline(lab["name"]) for lab in item.get("labels", [])],
                    created_at=item.get("created_at", ""),
                    updated_at=item.get("updated_at", ""),
                    comments=item.get("comments", 0),
                    url=item.get("html_url", ""),
                    is_pull_request="pull_request" in item,
                )
            )

        total = result.get("total_count", 0)
        has_more = inp.page * inp.per_page < total

        return SearchIssuesOutput(
            items=items,
            total_count=total,
            page=inp.page,
            has_more=has_more,
            notice=NOTICE,
        )

    return await guard.run(
        tool="search_issues",
        tier=Tier.READ,
        principal=principal,
        repo=inp.repo,
        number=None,
        fn=work,
    )


async def get_issue(
    inp: GetIssueInput,
    guard: Guard,
    github: GitHubClient,
    settings: Settings,
    principal: str = "local",
) -> IssueDetail:
    """Get detailed issue or PR information."""

    async def work(repo: str | None) -> IssueDetail:
        assert repo is not None

        issue = await github.get_issue(repo, inp.number)

        # Clean and wrap body
        body_clean = clean(issue.get("body") or "", max_chars=settings.max_output_chars)
        body_wrapped = wrap(body_clean, source="issue_body", repo=repo, ref=f"#{inp.number}")

        comments_list = None
        comments_truncated = False

        if inp.include_comments:
            raw_comments = await github.list_issue_comments(
                repo, inp.number, per_page=inp.comments_limit
            )
            comments_list = []
            for comment in raw_comments[: inp.comments_limit]:
                comment_clean = clean(
                    comment.get("body") or "", max_chars=settings.max_output_chars
                )
                comment_wrapped = wrap(
                    comment_clean,
                    source="comment",
                    repo=repo,
                    ref=f"#{inp.number}/comment/{comment.get('id')}",
                )
                from ..models import Comment
                comments_list.append(
                    Comment(
                        author=comment.get("user", {}).get("login", "unknown"),
                        created_at=comment.get("created_at", ""),
                        body=comment_wrapped,
                    )
                )
            comments_truncated = len(raw_comments) > inp.comments_limit

        return IssueDetail(
            number=issue["number"],
            title=inline(issue.get("title", ""), max_chars=200),
            state=issue.get("state", ""),
            author=issue.get("user", {}).get("login", "unknown"),
            labels=[inline(lab["name"]) for lab in issue.get("labels", [])],
            created_at=issue.get("created_at", ""),
            updated_at=issue.get("updated_at", ""),
            comments_count=issue.get("comments", 0),
            url=issue.get("html_url", ""),
            is_pull_request="pull_request" in issue,
            body=body_wrapped,
            comments=comments_list,
            comments_truncated=comments_truncated,
            injection_signals=list(body_clean.signals),
            notice=NOTICE,
        )

    return await guard.run(
        tool="get_issue",
        tier=Tier.READ,
        principal=principal,
        repo=inp.repo,
        number=inp.number,
        fn=work,
    )


async def get_pull_request(
    inp: GetPullRequestInput,
    guard: Guard,
    github: GitHubClient,
    settings: Settings,
    principal: str = "local",
) -> PullRequestDetail:
    """Get detailed pull request information."""

    async def work(repo: str | None) -> PullRequestDetail:
        assert repo is not None

        pr = await github.get_pull(repo, inp.number)

        # Clean and wrap body
        body_clean = clean(pr.get("body") or "", max_chars=settings.max_output_chars)
        body_wrapped = wrap(body_clean, source="pr_body", repo=repo, ref=f"#{inp.number}")

        return PullRequestDetail(
            number=pr["number"],
            title=inline(pr.get("title", ""), max_chars=200),
            state=pr.get("state", ""),
            draft=pr.get("draft", False),
            merged=pr.get("merged", False),
            author=pr.get("user", {}).get("login", "unknown"),
            base_ref=pr.get("base", {}).get("ref", ""),
            head_ref=pr.get("head", {}).get("ref", ""),
            additions=pr.get("additions", 0),
            deletions=pr.get("deletions", 0),
            changed_files=pr.get("changed_files", 0),
            labels=[inline(lab["name"]) for lab in pr.get("labels", [])],
            created_at=pr.get("created_at", ""),
            updated_at=pr.get("updated_at", ""),
            url=pr.get("html_url", ""),
            body=body_wrapped,
            injection_signals=list(body_clean.signals),
            notice=NOTICE,
        )

    return await guard.run(
        tool="get_pull_request",
        tier=Tier.READ,
        principal=principal,
        repo=inp.repo,
        number=inp.number,
        fn=work,
    )


async def list_pr_files(
    inp: ListPrFilesInput, guard: Guard, github: GitHubClient, principal: str = "local"
) -> PrFilesOutput:
    """List files changed in a pull request."""

    async def work(repo: str | None) -> PrFilesOutput:
        assert repo is not None

        raw_files = await github.list_pr_files(repo, inp.number, inp.page, inp.per_page)

        from ..models import PrFile
        files = [
            PrFile(
                filename=file["filename"],
                status=file.get("status", ""),
                additions=file.get("additions", 0),
                deletions=file.get("deletions", 0),
                changes=file.get("changes", 0),
            )
            for file in raw_files
        ]

        return PrFilesOutput(files=files, has_more=len(raw_files) == inp.per_page)

    return await guard.run(
        tool="list_pr_files",
        tier=Tier.READ,
        principal=principal,
        repo=inp.repo,
        number=inp.number,
        fn=work,
    )


async def get_pr_diff(
    inp: GetPrDiffInput,
    guard: Guard,
    github: GitHubClient,
    settings: Settings,
    principal: str = "local",
) -> PrDiffOutput:
    """Get pull request diff."""

    async def work(repo: str | None) -> PrDiffOutput:
        assert repo is not None

        # Stream diff with size limit
        diff_text, truncated = await github.stream_pr_diff(
            repo, inp.number, settings.max_diff_download_bytes
        )

        # Filter by path if requested
        files_included = 0
        if inp.path:
            # Simple filtering on diff boundaries
            lines = diff_text.split("\n")
            filtered = []
            in_target_file = False
            for line in lines:
                if line.startswith("diff --git"):
                    in_target_file = inp.path in line
                    if in_target_file:
                        files_included += 1
                if in_target_file:
                    filtered.append(line)
            diff_text = "\n".join(filtered)
        else:
            # Count files in full diff
            files_included = diff_text.count("diff --git")

        # Clean and wrap
        diff_clean = clean(diff_text, max_chars=settings.max_diff_chars)
        diff_wrapped = wrap(diff_clean, source="pr_diff", repo=repo, ref=f"#{inp.number}")

        return PrDiffOutput(
            diff=diff_wrapped,
            truncated=truncated or diff_clean.truncated,
            total_chars=diff_clean.total_chars,
            files_included=files_included,
            notice=NOTICE,
        )

    return await guard.run(
        tool="get_pr_diff",
        tier=Tier.READ,
        principal=principal,
        repo=inp.repo,
        number=inp.number,
        fn=work,
    )
