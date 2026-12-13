"""HMAC-signed, expiring, single-use handles for two-step mutations.

Handles encode:
- Action kind (labels.v1, comment.v1)
- Repository and issue/PR number
- Action-specific data (labels to add/remove, comment body)
- Principal identity (who requested it)
- Issued-at and expiry timestamps
- Unique JTI for single-use tracking

Format: ghm1.<base64url(payload)>.<base64url(hmac-sha256)>
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import contextlib
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any, Protocol

import redis.asyncio as redis

from .errors import HandleExpired, InvalidHandle

if TYPE_CHECKING:
    from redis.asyncio import Redis

_PREFIX = "ghm1"
_MAX_TOKEN_LEN = 8192


def _b64e(b: bytes) -> str:
    """URL-safe base64 encode without padding."""
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _b64d(s: str) -> bytes:
    """URL-safe base64 decode with padding restoration."""
    pad = "=" * (-len(s) % 4)
    return base64.b64decode(s.replace("-", "+").replace("_", "/") + pad, validate=True)


@dataclass(frozen=True)
class HandlePayload:
    """Decoded handle payload."""

    kind: str  # "labels.v1" | "comment.v1"
    repo: str
    number: int
    data: dict[str, Any]
    principal: str
    iat: int  # Issued at (Unix timestamp)
    exp: int  # Expiry (Unix timestamp)
    jti: str  # JWT ID (unique identifier for single-use)


class HandleCodec:
    """HMAC-based handle encoder/decoder."""

    def __init__(
        self, secret: bytes, ttl_seconds: int, clock: Callable[[], float] = time.time
    ) -> None:
        """Initialize codec.

        Args:
            secret: HMAC secret (>= 32 bytes)
            ttl_seconds: Time-to-live for handles
            clock: Clock function (injectable for testing)

        Raises:
            ValueError: If secret is too short
        """
        if len(secret) < 32:
            raise ValueError("handle secret must be >= 32 bytes")
        # Derive key with domain separation
        self._key = hmac.new(secret, b"patchfort/handle/v1", hashlib.sha256).digest()
        self._ttl = ttl_seconds
        self._clock = clock

    def _sign(self, body: str) -> str:
        """Compute HMAC signature for handle body."""
        return _b64e(hmac.new(self._key, f"{_PREFIX}.{body}".encode(), hashlib.sha256).digest())

    def mint(
        self, *, kind: str, repo: str, number: int, data: dict[str, Any], principal: str
    ) -> tuple[str, HandlePayload]:
        """Mint a new handle.

        Args:
            kind: Handle kind (e.g., "labels.v1", "comment.v1")
            repo: Repository (normalized)
            number: Issue/PR number
            data: Action-specific data
            principal: Requesting principal ID

        Returns:
            Tuple of (handle_string, payload)
        """
        now = int(self._clock())
        p = HandlePayload(
            kind, repo, number, data, principal, now, now + self._ttl, secrets.token_urlsafe(16)
        )
        body = _b64e(json.dumps(asdict(p), separators=(",", ":"), sort_keys=True).encode())
        return f"{_PREFIX}.{body}.{self._sign(body)}", p

    def verify(self, token: str, *, expected_kind: str, principal: str) -> HandlePayload:
        """Verify and decode a handle.

        Args:
            token: Handle string
            expected_kind: Expected handle kind
            principal: Current principal (must match)

        Returns:
            Decoded payload

        Raises:
            InvalidHandle: If handle is invalid, tampered, wrong kind, or wrong principal
            HandleExpired: If handle has expired
        """
        try:
            # Basic format checks
            if not isinstance(token, str) or len(token) > _MAX_TOKEN_LEN:
                raise InvalidHandle("Invalid handle.")
            parts = token.split(".")
            if len(parts) != 3 or parts[0] != _PREFIX:
                raise InvalidHandle("Invalid handle.")

            _, body, sig = parts

            # Verify signature (constant-time)
            if not hmac.compare_digest(sig.encode("utf-8", "replace"), self._sign(body).encode()):
                raise InvalidHandle("Invalid handle.")

            # Decode payload
            p = HandlePayload(**json.loads(_b64d(body)))

        except (ValueError, TypeError, binascii.Error) as exc:
            raise InvalidHandle("Invalid handle.") from exc

        # Verify kind
        if p.kind != expected_kind:
            raise InvalidHandle("This handle is for a different action.")

        # Verify principal (constant-time)
        if not hmac.compare_digest(p.principal.encode(), principal.encode()):
            raise InvalidHandle("This handle was not issued to this client.")

        # Check expiry
        if self._clock() >= p.exp:
            raise HandleExpired("Handle expired; call the propose tool again.")

        return p

    def decode(self, token: str, *, expected_kind: str) -> HandlePayload:
        """Decode a handle without verifying the principal.

        Used for previewing handle contents in elicitation resolvers.

        Args:
            token: Handle string
            expected_kind: Expected handle kind

        Returns:
            Decoded payload

        Raises:
            InvalidHandle: If handle is invalid, tampered, or wrong kind
            HandleExpired: If handle has expired
        """
        try:
            if not isinstance(token, str) or len(token) > _MAX_TOKEN_LEN:
                raise InvalidHandle("Invalid handle.")
            parts = token.split(".")
            if len(parts) != 3 or parts[0] != _PREFIX:
                raise InvalidHandle("Invalid handle.")

            _, body, sig = parts

            # Verify signature (constant-time)
            if not hmac.compare_digest(sig.encode("utf-8", "replace"), self._sign(body).encode()):
                raise InvalidHandle("Invalid handle.")

            p = HandlePayload(**json.loads(_b64d(body)))

        except (ValueError, TypeError, binascii.Error) as exc:
            raise InvalidHandle("Invalid handle.") from exc

        if p.kind != expected_kind:
            raise InvalidHandle("This handle is for a different action.")

        if self._clock() >= p.exp:
            raise HandleExpired("Handle expired; call the propose tool again.")

        return p


class ConsumedStore(Protocol):
    """Protocol for single-use handle tracking."""

    async def consume(self, jti: str, exp: int) -> bool:
        """Mark a handle JTI as consumed.

        Args:
            jti: Handle unique ID
            exp: Handle expiry timestamp

        Returns:
            True if first consumption, False if replayed
        """
        ...


class InMemoryConsumedStore:
    """In-memory consumed handle store (single-process only)."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._seen: dict[str, int] = {}
        self._clock = clock
        self._lock = asyncio.Lock()

    async def consume(self, jti: str, exp: int) -> bool:
        """Mark JTI as consumed."""
        async with self._lock:
            now = self._clock()
            # Clean up expired entries
            self._seen = {k: v for k, v in self._seen.items() if v > now}
            # Check and mark
            if jti in self._seen:
                return False
            self._seen[jti] = exp
            return True


class SqliteConsumedStore:
    """SQLite-backed consumed handle store (multi-process safe)."""

    def __init__(self, path: str, clock: Callable[[], float] = time.time) -> None:
        self._path = path
        self._clock = clock
        # Initialize database
        with contextlib.closing(self._connect()) as c, c:
            c.execute("PRAGMA journal_mode=WAL")
            c.execute(
                "CREATE TABLE IF NOT EXISTS consumed (jti TEXT PRIMARY KEY, exp INTEGER NOT NULL)"
            )
            c.execute("CREATE INDEX IF NOT EXISTS idx_exp ON consumed(exp)")

    def _connect(self) -> sqlite3.Connection:
        """Create a connection to the database."""
        return sqlite3.connect(self._path, timeout=5.0)

    def _consume_sync(self, jti: str, exp: int) -> bool:
        """Synchronous consume operation."""
        with contextlib.closing(self._connect()) as c, c:
            # Clean up expired entries
            c.execute("DELETE FROM consumed WHERE exp < ?", (int(self._clock()),))
            # Insert (ignore if exists)
            cur = c.execute("INSERT OR IGNORE INTO consumed(jti, exp) VALUES (?, ?)", (jti, exp))
            return cur.rowcount == 1

    async def consume(self, jti: str, exp: int) -> bool:
        """Mark JTI as consumed (async wrapper)."""
        return await asyncio.to_thread(self._consume_sync, jti, exp)


class RedisConsumedStore:
    """Redis-backed consumed handle store (multi-instance safe)."""

    def __init__(
        self,
        url: str,
        clock: Callable[[], float] = time.time,
        key_prefix: str = "patchfort:consumed:",
    ) -> None:
        """Initialize Redis store.

        Args:
            url: Redis connection URL (e.g., redis://localhost:6379/0)
            clock: Clock function (injectable for testing)
            key_prefix: Prefix for Redis keys
        """
        self._url = url
        self._clock = clock
        self._key_prefix = key_prefix
        self._client: Redis | None = None

    async def _get_client(self) -> Redis:
        """Get or create Redis client."""
        if self._client is None:
            self._client = redis.from_url(self._url, decode_responses=True)
        return self._client

    async def close(self) -> None:
        """Close Redis connection."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def consume(self, jti: str, exp: int) -> bool:
        """Mark JTI as consumed using Redis SET NX with TTL.

        Args:
            jti: Handle unique ID
            exp: Handle expiry timestamp (Unix timestamp)

        Returns:
            True if first consumption, False if replayed
        """
        client = await self._get_client()
        key = f"{self._key_prefix}{jti}"
        now = int(self._clock())
        ttl = max(1, exp - now)

        # Use SET NX EX for atomic check-and-set with TTL
        result = await client.set(key, "1", nx=True, ex=ttl)
        return result is True
