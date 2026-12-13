"""Elicitation-based confirmation for mutation tools."""

from __future__ import annotations

from typing import Generic, TypeVar

from mcp.server.elicitation import (
    AcceptedElicitation,
    CancelledElicitation,
    DeclinedElicitation,
    ElicitationResult,
)
from mcp.server.mcpserver import Elicit
from pydantic import BaseModel, Field

from .errors import GhTriageError

T = TypeVar("T", bound=BaseModel)


class Confirm(BaseModel):
    """Confirmation schema for elicitation."""

    ok: bool = Field(description="Confirm the action")


async def confirm_action(message: str) -> Elicit[Confirm]:
    """Create an elicitation request for confirmation."""
    return Elicit(message=message, schema=Confirm)


def format_labels_confirmation(
    repo: str, number: int, add: list[str], remove: list[str]
) -> str:
    """Format human-readable confirmation prompt for label mutations."""
    changes = []
    if add:
        changes.append(f"add: {', '.join(add)}")
    if remove:
        changes.append(f"remove: {', '.join(remove)}")
    return f"Apply label changes to {repo}#{number}? Changes: {'; '.join(changes)}"


def format_comment_confirmation(repo: str, number: int, body: str) -> str:
    """Format human-readable confirmation prompt for posting a comment."""
    preview = body[:200] + ("..." if len(body) > 200 else "")
    return f"Post comment to {repo}#{number}? Preview: {preview}"


def ensure_confirmed(confirm: ElicitationResult[Confirm] | None, action_desc: str) -> None:
    """Validate an elicitation result when confirmation was requested."""
    if confirm is None:
        return
    if confirm.action == "decline":
        raise ConfirmationDeclinedError(f"User declined to {action_desc}")
    if confirm.action == "cancel":
        raise ConfirmationCancelledError(f"User cancelled the {action_desc}")
    if confirm.action == "accept" and not confirm.data.ok:
        raise ConfirmationDeclinedError(f"User declined to {action_desc}")


class ConfirmationResult(Generic[T]):
    """Result of a confirmation elicitation."""

    def __init__(
        self,
        accepted: AcceptedElicitation[Confirm] | None = None,
        declined: DeclinedElicitation | None = None,
        cancelled: CancelledElicitation | None = None,
    ) -> None:
        self._accepted = accepted
        self._declined = declined
        self._cancelled = cancelled

    @property
    def is_confirmed(self) -> bool:
        """True if the user explicitly confirmed (accepted with ok=True)."""
        return self._accepted is not None and self._accepted.data.ok is True

    @property
    def is_declined(self) -> bool:
        """True if the user explicitly declined."""
        return self._declined is not None

    @property
    def is_cancelled(self) -> bool:
        """True if the user cancelled the confirmation."""
        return self._cancelled is not None

    def assert_confirmed(self) -> None:
        """Raise an error if not confirmed."""
        if self.is_declined:
            raise ConfirmationDeclinedError("User declined the confirmation")
        if self.is_cancelled:
            raise ConfirmationCancelledError("User cancelled the confirmation")
        if not self.is_confirmed:
            raise ConfirmationError("Confirmation required but not received")


class ConfirmationError(GhTriageError):
    """Base error for confirmation issues."""

    code = "CONFIRMATION_REQUIRED"


class ConfirmationDeclinedError(ConfirmationError):
    """Raised when user declines confirmation."""

    code = "CONFIRMATION_DECLINED"


class ConfirmationCancelledError(ConfirmationError):
    """Raised when user cancels confirmation."""

    code = "CONFIRMATION_CANCELLED"
