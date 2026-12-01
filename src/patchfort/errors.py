"""Typed error hierarchy for patchfort.

All errors inherit from GhTriageError and carry a stable error code.
Error messages are safe to return to clients (no stack traces, tokens, or upstream details).
"""


class GhTriageError(Exception):
    """Base exception for all patchfort errors."""

    code = "ERROR"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ValidationFailed(GhTriageError):
    """Input validation failed."""

    code = "VALIDATION_ERROR"


class RepoNotAllowed(GhTriageError):
    """Repository not in allowlist."""

    code = "REPO_NOT_ALLOWED"


class TierDisabled(GhTriageError):
    """Requested capability tier is disabled."""

    code = "TIER_DISABLED"


class Unauthorized(GhTriageError):
    """Authentication or authorization failed."""

    code = "UNAUTHORIZED"


class NotFound(GhTriageError):
    """Resource not found or not visible."""

    code = "NOT_FOUND"


class RateLimited(GhTriageError):
    """Rate limit exceeded."""

    code = "RATE_LIMITED"


class UpstreamError(GhTriageError):
    """GitHub API returned an error."""

    code = "UPSTREAM_ERROR"


class InvalidHandle(GhTriageError):
    """Handle is invalid, tampered, or for wrong action."""

    code = "INVALID_HANDLE"


class HandleExpired(GhTriageError):
    """Handle has expired."""

    code = "HANDLE_EXPIRED"


class HandleReplayed(GhTriageError):
    """Handle has already been consumed."""

    code = "HANDLE_REPLAYED"


class InternalError(GhTriageError):
    """Internal server error (details logged but not exposed)."""

    code = "INTERNAL"
