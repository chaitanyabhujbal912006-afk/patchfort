"""Tests for AI-authored comment content policy (S11)."""

import pytest

from patchfort.comment_policy import validate_and_process_comment
from patchfort.errors import ValidationFailed

HOSTS = ("github.com",)
FOOTER = "_Posted by an AI assistant._"


def _run(body: str, *, max_chars: int = 2000, hosts=HOSTS, footer: str = FOOTER) -> str:
    return validate_and_process_comment(body, max_chars=max_chars, link_hosts=hosts, footer=footer)


class TestCommentPolicy:
    def test_valid_plain_comment(self):
        out = _run("This looks like a real bug.")
        assert "This looks like a real bug." in out
        assert out.endswith(FOOTER)

    def test_reject_empty(self):
        with pytest.raises(ValidationFailed, match="empty"):
            _run("")

    def test_reject_whitespace_only(self):
        with pytest.raises(ValidationFailed, match="empty"):
            _run("   \n\t  ")

    def test_reject_over_max_chars(self):
        with pytest.raises(ValidationFailed, match="exceeds"):
            _run("a" * 11, max_chars=10)

    def test_reject_invisible_unicode(self):
        with pytest.raises(ValidationFailed, match="invisible"):
            _run("Hello\u200bworld")

    def test_reject_control_chars(self):
        with pytest.raises(ValidationFailed, match="control"):
            _run("Hello\x00world")

    def test_reject_markdown_image(self):
        with pytest.raises(ValidationFailed, match="images"):
            _run("Look ![alt](https://evil.example/x.png)")

    def test_reject_html_tag(self):
        with pytest.raises(ValidationFailed, match="HTML"):
            _run("Hello <b>world</b>")

    def test_reject_http_url(self):
        with pytest.raises(ValidationFailed, match="http://"):
            _run("See http://insecure.example/page")

    def test_reject_foreign_https_host(self):
        with pytest.raises(ValidationFailed, match="disallowed host"):
            _run("See https://evil.example/page")

    def test_allow_https_github_host(self):
        out = _run("See https://github.com/test/repo1/issues/1")
        assert "https://github.com/test/repo1/issues/1" in out

    def test_allow_subdomain_of_allowed_host(self):
        out = _run("See https://docs.github.com/en")
        assert "docs.github.com" in out

    def test_code_fence_exempt_from_checks(self):
        # HTML / http inside a fenced code block must not be rejected
        body = 'Example:\n```html\n<a href="http://x">hi</a>\n```\n'
        out = _run(body)
        assert "```html" in out

    def test_inline_code_exempt_from_checks(self):
        out = _run("Use `http://example` literally.")
        assert "`http://example`" in out

    def test_user_mention_wrapped(self):
        out = _run("Thanks @octo-test for the report.")
        assert "`@octo-test`" in out

    def test_team_mention_wrapped(self):
        out = _run("Loop in @acme/team please.")
        assert "`@acme/team`" in out

    def test_footer_appended_on_new_paragraph(self):
        out = _run("Body.")
        assert out.endswith("\n\n" + FOOTER)

    def test_size_counted_before_footer(self):
        # Body of exactly max_chars is allowed; footer is extra.
        out = _run("a" * 10, max_chars=10)
        assert out.rstrip("\n").endswith(FOOTER)
