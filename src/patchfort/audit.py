"""Structured audit logging.

Logs all tool invocations with:
- Timestamp (ISO 8601 UTC)
- Request ID
- Principal
- Tool name and tier
- Repository and issue/PR number
- Outcome (ok/denied/error)
- Error code
- Duration

All logs are JSONL format with secrets redacted.
Never logs bodies, diffs, comments, or other large content.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, TextIO

from .redact import redact


class AuditLogger:
    """Structured audit logger for all tool calls."""

    def __init__(self, path: str | None, secrets: tuple[str, ...] = ()) -> None:
        """Initialize audit logger.

        Args:
            path: Path to JSONL log file, or None for stderr
            secrets: Additional secrets to redact (beyond GitHub tokens)
        """
        self._path = path
        self._secrets = secrets
        self._file: TextIO | None = None

        if path:
            # Open file in append mode
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            self._file = open(path, "a", encoding="utf-8")  # noqa: SIM115

    def _get_stream(self) -> TextIO:
        """Get output stream (file or stderr)."""
        return self._file if self._file else sys.stderr

    def _redact_value(self, value: Any) -> Any:
        """Recursively redact secrets from values."""
        if isinstance(value, str):
            return redact(value, self._secrets)
        elif isinstance(value, dict):
            return {k: self._redact_value(v) for k, v in value.items()}
        elif isinstance(value, (list, tuple)):
            return type(value)(self._redact_value(v) for v in value)
        return value

    def record(self, **fields: Any) -> None:
        """Record an audit log entry.

        Args:
            **fields: Log fields (all string values will be redacted)
        """
        # Add timestamp if not present
        if "ts" not in fields:
            fields["ts"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

        # Redact all string values
        safe_fields = self._redact_value(fields)

        # Write as single JSON line
        stream = self._get_stream()
        stream.write(json.dumps(safe_fields, sort_keys=True) + "\n")
        stream.flush()

    def record_exception(self, tool: str, exc: Exception) -> None:
        """Record an exception (with full redacted details to stderr).

        Args:
            tool: Tool name that raised the exception
            exc: Exception instance
        """
        # Log full exception to stderr (redacted)
        import traceback

        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        redacted_tb = redact(tb, self._secrets)
        sys.stderr.write(f"ERROR in {tool}: {redacted_tb}\n")
        sys.stderr.flush()

    def __del__(self) -> None:
        """Close log file on cleanup."""
        if self._file:
            self._file.close()
