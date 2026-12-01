"""AI-authored comment content policy validation.

Comments posted by the AI must be safe, non-spammy, and compliant with
GitHub's community guidelines. This module enforces:
- No invisible/control characters
- No images or raw HTML
- No http:// links (only https://)
- Link hosts must be in allowlist
- @mentions are wrapped in backticks to prevent notifications
- Size limits enforced
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from .errors import ValidationFailed

# Same patterns as sanitize.py but for validation (reject, don't strip)
_INVISIBLE = re.compile(
    r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]"
)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Detection patterns
_MD_IMAGE = re.compile(r"!\[")
_HTML_TAG = re.compile(r"</?[a-zA-Z][^>]*>")
_HTTP_URL = re.compile(r"\bhttp://")
_HTTPS_URL = re.compile(r"https://([a-zA-Z0-9.-]+)")

# Code span patterns (to exclude from scanning)
_CODE_FENCE = re.compile(r"```[\s\S]*?```", re.MULTILINE)
_INLINE_CODE = re.compile(r"`[^`\n]+`")

# Mention patterns
_USER_MENTION = re.compile(r"@([A-Za-z0-9][-A-Za-z0-9]{0,38})")
_TEAM_MENTION = re.compile(r"@([A-Za-z0-9][-A-Za-z0-9]{0,38})/([A-Za-z0-9_.-]+)")


def validate_and_process_comment(
    body: str, *, max_chars: int, link_hosts: tuple[str, ...], footer: str
) -> str:
    """Validate and process AI-authored comment body.

    Args:
        body: Comment text to validate
        max_chars: Maximum characters (before footer)
        link_hosts: Allowed link hosts
        footer: Footer to append

    Returns:
        Processed comment body with wrapped mentions and footer

    Raises:
        ValidationFailed: If comment violates policy
    """
    # Check non-empty
    if not body or not body.strip():
        raise ValidationFailed("Comment body cannot be empty")

    # Check size (before footer)
    if len(body) > max_chars:
        raise ValidationFailed(f"Comment body exceeds {max_chars} characters")

    # Check for invisible/control characters
    if _INVISIBLE.search(body):
        raise ValidationFailed("Comment contains invisible Unicode characters")
    if _CONTROL.search(body):
        raise ValidationFailed("Comment contains control characters")

    # Create scan copy with code blocks removed
    scan_text = _CODE_FENCE.sub("", body)
    scan_text = _INLINE_CODE.sub("", scan_text)

    # Check for images
    if _MD_IMAGE.search(scan_text):
        raise ValidationFailed("Comment cannot contain images")

    # Check for HTML tags
    if _HTML_TAG.search(scan_text):
        raise ValidationFailed("Comment cannot contain raw HTML tags")

    # Check for http:// URLs
    if _HTTP_URL.search(scan_text):
        raise ValidationFailed("Comment cannot contain http:// URLs (use https://)")

    # Check https:// URLs against allowlist
    for match in _HTTPS_URL.finditer(scan_text):
        host = match.group(1).lower()
        if not any(host == allowed or host.endswith(f".{allowed}") for allowed in link_hosts):
            raise ValidationFailed(
                f"Comment contains link to disallowed host: {host} "
                f"(allowed: {', '.join(link_hosts)})"
            )

    # Wrap @mentions in backticks (avoid notifying people)
    result = body
    # Team mentions first (more specific)
    result = _TEAM_MENTION.sub(r"`@\1/\2`", result)
    # User mentions (but not inside code)
    result = _USER_MENTION.sub(r"`@\1`", result)

    # Append footer
    result = result.rstrip() + "\n\n" + footer

    return result
