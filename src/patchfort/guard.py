"""Guard - The single security choke point for all tool calls.

Every tool invocation must pass through Guard.run, which:
1. Checks tier is enabled (defense in depth)
2. Checks rate limits
3. Validates repository against allowlist
4. Executes the tool function
5. Logs the outcome to audit log
6. Converts unexpected exceptions to safe errors
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable
from typing import TypeVar

from .allowlist import RepoPolicy
from .audit import AuditLogger
from .config import Settings, Tier
from .errors import (
    GhTriageError,
    InternalError,
    RateLimited,
    RepoNotAllowed,
    TierDisabled,
    Unauthorized,
)
from .ratelimit import RateLimiter

T = TypeVar("T")

# Errors that should be classified as "denied" rather than "error"
_DENIED = (RepoNotAllowed, TierDisabled, RateLimited, Unauthorized)


class Guard:
    """Security choke point for all tool calls."""

    def __init__(
        self, settings: Settings, policy: RepoPolicy, limiter: RateLimiter, audit: AuditLogger
    ) -> None:
        """Initialize guard with dependencies.

        Args:
            settings: Server configuration
            policy: Repository allowlist policy
            limiter: Rate limiter
            audit: Audit logger
        """
        self._settings = settings
        self._policy = policy
        self._limiter = limiter
        self._audit = audit

    async def run(
        self,
        *,
        tool: str,
        tier: Tier,
        principal: str,
        repo: str | None,
        number: int | None,
        fn: Callable[[str | None], Awaitable[T]],
    ) -> T:
        """Execute a tool call with security checks.

        Args:
            tool: Tool name
            tier: Required capability tier
            principal: Principal identifier
            repo: Repository (or None if not repo-specific)
            number: Issue/PR number (or None if not applicable)
            fn: Async function to execute (receives normalized repo)

        Returns:
            Result from fn

        Raises:
            TierDisabled: If tier not enabled
            RateLimited: If rate limit exceeded
            RepoNotAllowed: If repo not in allowlist
            GhTriageError: Other known errors
            InternalError: Wrapped unexpected errors
        """
        started = time.monotonic()
        outcome = "ok"
        code: str | None = None
        norm_repo: str | None = None

        try:
            # S1: Check tier is enabled (defense in depth)
            if tier not in self._settings.tier_set:
                raise TierDisabled("This capability is disabled on this server.")

            # S8: Check rate limit
            self._limiter.check(principal, write=(tier is not Tier.READ))

            # S2: Check repository allowlist
            if repo is not None:
                norm_repo = self._policy.check(repo)

            # Execute the tool
            return await fn(norm_repo)

        except GhTriageError as exc:
            # Known error - classify and re-raise
            outcome = "denied" if isinstance(exc, _DENIED) else "error"
            code = exc.code
            raise

        except Exception as exc:
            # Unexpected error - log details, hide from client
            outcome = "error"
            code = "INTERNAL"
            self._audit.record_exception(tool=tool, exc=exc)
            raise InternalError("Internal error.") from None

        finally:
            # S10: Always log to audit
            duration_ms = int((time.monotonic() - started) * 1000)
            self._audit.record(
                request_id=uuid.uuid4().hex,
                principal=principal,
                tool=tool,
                tier=tier.value,
                repo=norm_repo or (repo if repo is None else "<invalid-or-denied>"),
                number=number,
                outcome=outcome,
                code=code,
                duration_ms=duration_ms,
            )
