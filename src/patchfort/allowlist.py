"""Repository allowlist validation.

Ensures all repository access goes through validation and normalization.
Prevents path traversal, case confusion, and unauthorized repo access.
"""

from __future__ import annotations

import re

from .errors import RepoNotAllowed, ValidationFailed

_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")


def normalize_repo(repo: str) -> str:
    """Normalize and validate a repository string.

    Args:
        repo: Repository in owner/name format

    Returns:
        Normalized lowercase repository string

    Raises:
        ValidationFailed: If repo format is invalid
    """
    repo = repo.strip()
    if not _REPO_RE.fullmatch(repo) or any(s in {".", ".."} for s in repo.split("/")):
        raise ValidationFailed("repo must look like 'owner/name'.")
    return repo.lower()


class RepoPolicy:
    """Repository allowlist policy checker.

    Supports exact matches (owner/repo) and wildcard matches (owner/*).
    All comparisons are case-insensitive.
    """

    def __init__(self, patterns: tuple[str, ...]) -> None:
        """Initialize policy from patterns.

        Args:
            patterns: Tuple of patterns like 'owner/repo' or 'owner/*'
        """
        self._exact = frozenset(p for p in patterns if not p.endswith("/*"))
        self._owners = frozenset(p[:-2] for p in patterns if p.endswith("/*"))

    def check(self, repo: str) -> str:
        """Check if repository is allowed by policy.

        Args:
            repo: Repository to check (will be normalized)

        Returns:
            Normalized repository string if allowed

        Raises:
            ValidationFailed: If repo format is invalid
            RepoNotAllowed: If repo is not in allowlist
        """
        norm = normalize_repo(repo)
        owner = norm.split("/", 1)[0]
        if norm in self._exact or owner in self._owners:
            return norm
        raise RepoNotAllowed("This repository is not permitted by server policy.")
