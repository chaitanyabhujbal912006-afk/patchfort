"""Secret redaction utilities.

Prevents tokens, credentials, and other secrets from appearing in logs,
error messages, audit trails, and tool outputs.
"""

from __future__ import annotations

import re

# GitHub token patterns
_GH_TOKEN_PATTERNS = [
    re.compile(r"\bghp_[A-Za-z0-9]{36,}\b"),  # Classic personal access token
    re.compile(r"\bgho_[A-Za-z0-9]{36,}\b"),  # OAuth access token
    re.compile(r"\bghu_[A-Za-z0-9]{36,}\b"),  # User-to-server token
    re.compile(r"\bghs_[A-Za-z0-9]{36,}\b"),  # Server-to-server token
    re.compile(r"\bghr_[A-Za-z0-9]{36,}\b"),  # Refresh token
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{50,}\b"),  # Fine-grained PAT
]

# Authorization header pattern
_AUTH_HEADER = re.compile(r"(?i)\bauthorization\s*:\s*[^\s]+.*", re.MULTILINE)

REDACTED = "[REDACTED]"


def redact(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    """Redact secrets from text.

    Removes:
    - GitHub token patterns (ghp_, gho_, ghu_, ghs_, ghr_, github_pat_)
    - Authorization headers
    - Any extra secrets provided (>= 8 chars)

    Args:
        text: Text to redact
        extra_secrets: Additional secret strings to redact

    Returns:
        Text with secrets replaced by [REDACTED]
    """
    result = text

    # Redact GitHub tokens
    for pattern in _GH_TOKEN_PATTERNS:
        result = pattern.sub(REDACTED, result)

    # Redact Authorization headers
    result = _AUTH_HEADER.sub(f"Authorization: {REDACTED}", result)

    # Redact extra secrets (only if >= 8 chars to avoid false positives)
    for secret in extra_secrets:
        if len(secret) >= 8:
            result = result.replace(secret, REDACTED)

    return result
