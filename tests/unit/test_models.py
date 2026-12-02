"""Tests for Pydantic input/output models."""

import pytest
from pydantic import ValidationError

from patchfort import models


class TestInputModelsForbidExtra:
    def test_get_policy_rejects_extra(self):
        with pytest.raises(ValidationError):
            models.GetPolicyInput(extra_field=1)  # type: ignore[call-arg]

    def test_list_labels_defaults(self):
        m = models.ListLabelsInput(repo="a/b")
        assert m.page == 1

    def test_list_labels_page_bounds(self):
        with pytest.raises(ValidationError):
            models.ListLabelsInput(repo="a/b", page=0)
        with pytest.raises(ValidationError):
            models.ListLabelsInput(repo="a/b", page=101)

    def test_search_issues_kind_enum(self):
        m = models.SearchIssuesInput(repo="a/b", kind="pr")
        assert m.kind == "pr"
        assert m.per_page == 20
        with pytest.raises(ValidationError):
            models.SearchIssuesInput(repo="a/b", kind="other")  # type: ignore[arg-type]

    def test_search_issues_query_max_length(self):
        with pytest.raises(ValidationError):
            models.SearchIssuesInput(repo="a/b", kind="issue", query="x" * 257)

    def test_search_issues_labels_max(self):
        with pytest.raises(ValidationError):
            models.SearchIssuesInput(
                repo="a/b", kind="issue", labels=["a", "b", "c", "d", "e", "f"]
            )

    def test_get_issue_number_positive(self):
        with pytest.raises(ValidationError):
            models.GetIssueInput(repo="a/b", number=0)

    def test_get_issue_comments_limit_bounds(self):
        with pytest.raises(ValidationError):
            models.GetIssueInput(repo="a/b", number=1, comments_limit=31)

    def test_propose_labels_max_ten(self):
        with pytest.raises(ValidationError):
            models.ProposeLabelsInput(repo="a/b", number=1, add=[str(i) for i in range(11)])

    def test_apply_labels_requires_handle(self):
        m = models.ApplyLabelsInput(handle="ghm1.x.y")
        assert m.handle == "ghm1.x.y"

    def test_forbid_extra_on_get_issue(self):
        with pytest.raises(ValidationError):
            models.GetIssueInput(repo="a/b", number=1, bogus=True)  # type: ignore[call-arg]


class TestOutputModels:
    def test_issue_detail_roundtrip(self):
        out = models.IssueDetail(
            number=1,
            title="t",
            state="open",
            author="a",
            labels=["bug"],
            created_at="2024-01-01T00:00:00Z",
            updated_at="2024-01-01T00:00:00Z",
            comments_count=0,
            url="https://github.com/a/b/issues/1",
            is_pull_request=False,
            body="<untrusted_content>...</untrusted_content>",
            comments=None,
            comments_truncated=False,
            injection_signals=[],
            notice="n",
        )
        assert out.number == 1
        assert out.comments is None

    def test_policy_info_fields(self):
        info = models.PolicyInfo(
            name="patchfort",
            version="0.1.0",
            spec_revisions=["2026-07-28"],
            enabled_tiers=["read"],
            allowed_repos=["a/b"],
            handle_ttl_seconds=600,
            max_output_chars=20000,
            max_diff_chars=40000,
            max_comment_chars=2000,
            rate_limit_per_min=60,
            write_rate_limit_per_min=10,
        )
        assert "read" in info.enabled_tiers
