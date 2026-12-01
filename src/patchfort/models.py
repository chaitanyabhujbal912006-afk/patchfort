"""Pydantic models for tool inputs and outputs.

All input models have extra="forbid" to reject unknown fields.
All output models include appropriate metadata and notices for untrusted content.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---- Input Models ----


class GetPolicyInput(BaseModel):
    """Input for get_policy (no parameters)."""

    model_config = ConfigDict(extra="forbid")


class ListLabelsInput(BaseModel):
    """Input for list_labels."""

    model_config = ConfigDict(extra="forbid")

    repo: str
    page: int = Field(1, ge=1, le=100)


class SearchIssuesInput(BaseModel):
    """Input for search_issues."""

    model_config = ConfigDict(extra="forbid")

    repo: str
    kind: Literal["issue", "pr"]
    query: str = Field("", max_length=256)
    state: Literal["open", "closed", "all"] = "open"
    labels: list[str] = Field(default_factory=list, max_length=5)
    author: str | None = Field(None, max_length=40)
    page: int = Field(1, ge=1, le=100)
    per_page: int = Field(20, ge=1, le=50)


class GetIssueInput(BaseModel):
    """Input for get_issue."""

    model_config = ConfigDict(extra="forbid")

    repo: str
    number: int = Field(ge=1)
    include_comments: bool = False
    comments_limit: int = Field(10, ge=1, le=30)


class GetPullRequestInput(BaseModel):
    """Input for get_pull_request."""

    model_config = ConfigDict(extra="forbid")

    repo: str
    number: int = Field(ge=1)


class ListPrFilesInput(BaseModel):
    """Input for list_pr_files."""

    model_config = ConfigDict(extra="forbid")

    repo: str
    number: int = Field(ge=1)
    page: int = Field(1, ge=1, le=100)
    per_page: int = Field(50, ge=1, le=100)


class GetPrDiffInput(BaseModel):
    """Input for get_pr_diff."""

    model_config = ConfigDict(extra="forbid")

    repo: str
    number: int = Field(ge=1)
    path: str | None = None


class ProposeLabelsInput(BaseModel):
    """Input for propose_labels."""

    model_config = ConfigDict(extra="forbid")

    repo: str
    number: int = Field(ge=1)
    add: list[str] = Field(default_factory=list, max_length=10)
    remove: list[str] = Field(default_factory=list, max_length=10)


class ApplyLabelsInput(BaseModel):
    """Input for apply_labels."""

    model_config = ConfigDict(extra="forbid")

    handle: str


class ProposeCommentInput(BaseModel):
    """Input for propose_comment."""

    model_config = ConfigDict(extra="forbid")

    repo: str
    number: int = Field(ge=1)
    body: str


class PostCommentInput(BaseModel):
    """Input for post_comment."""

    model_config = ConfigDict(extra="forbid")

    handle: str


# ---- Output Models ----


class PolicyInfo(BaseModel):
    """Server policy and capabilities."""

    name: str
    version: str
    spec_revisions: list[str]
    enabled_tiers: list[str]
    allowed_repos: list[str]
    handle_ttl_seconds: int
    max_output_chars: int
    max_diff_chars: int
    max_comment_chars: int
    rate_limit_per_min: int
    write_rate_limit_per_min: int


class Label(BaseModel):
    """GitHub label."""

    name: str
    description: str | None
    color: str


class LabelsOutput(BaseModel):
    """Output for list_labels."""

    labels: list[Label]
    has_more: bool


class IssueSummary(BaseModel):
    """Summary information for an issue/PR."""

    number: int
    title: str
    state: str
    author: str
    labels: list[str]
    created_at: str
    updated_at: str
    comments: int
    url: str
    is_pull_request: bool


class SearchIssuesOutput(BaseModel):
    """Output for search_issues."""

    items: list[IssueSummary]
    total_count: int
    page: int
    has_more: bool
    notice: str


class Comment(BaseModel):
    """Issue/PR comment."""

    author: str
    created_at: str
    body: str  # Wrapped in untrusted_content tags


class IssueDetail(BaseModel):
    """Detailed issue information."""

    number: int
    title: str
    state: str
    author: str
    labels: list[str]
    created_at: str
    updated_at: str
    comments_count: int
    url: str
    is_pull_request: bool
    body: str  # Wrapped in untrusted_content tags
    comments: list[Comment] | None = None
    comments_truncated: bool = False
    injection_signals: list[str]
    notice: str


class PullRequestDetail(BaseModel):
    """Detailed PR information."""

    number: int
    title: str
    state: str
    draft: bool
    merged: bool
    author: str
    base_ref: str
    head_ref: str
    additions: int
    deletions: int
    changed_files: int
    labels: list[str]
    created_at: str
    updated_at: str
    url: str
    body: str  # Wrapped
    injection_signals: list[str]
    notice: str


class PrFile(BaseModel):
    """File changed in a PR."""

    filename: str
    status: str
    additions: int
    deletions: int
    changes: int


class PrFilesOutput(BaseModel):
    """Output for list_pr_files."""

    files: list[PrFile]
    has_more: bool


class PrDiffOutput(BaseModel):
    """Output for get_pr_diff."""

    diff: str  # Wrapped
    truncated: bool
    total_chars: int
    files_included: int
    notice: str


class LabelsPreview(BaseModel):
    """Preview of label changes."""

    repo: str
    number: int
    title: str
    current_labels: list[str]
    will_add: list[str]
    will_remove: list[str]


class ProposeLabelsOutput(BaseModel):
    """Output for propose_labels."""

    handle: str
    expires_at: str
    preview: LabelsPreview


class ApplyLabelsOutput(BaseModel):
    """Output for apply_labels."""

    repo: str
    number: int
    resulting_labels: list[str]


class CommentPreview(BaseModel):
    """Preview of comment to be posted."""

    repo: str
    number: int
    rendered_body: str


class ProposeCommentOutput(BaseModel):
    """Output for propose_comment."""

    handle: str
    expires_at: str
    preview: CommentPreview


class PostCommentOutput(BaseModel):
    """Output for post_comment."""

    comment_url: str
    comment_id: int
