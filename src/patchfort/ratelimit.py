"""Token bucket rate limiting per principal.

Prevents DoS and cost abuse by limiting request rates per principal
across different capability tiers.
"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Callable

from .errors import RateLimited


class TokenBucket:
    """Token bucket for rate limiting a single principal."""

    def __init__(
        self, capacity: int, refill_rate: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        """Initialize token bucket.

        Args:
            capacity: Maximum tokens (burst limit)
            refill_rate: Tokens per second
            clock: Clock function (injectable for testing)
        """
        self._capacity = capacity
        self._refill_rate = refill_rate
        self._clock = clock
        self._tokens = float(capacity)
        self._last_refill = clock()

    def _refill(self) -> None:
        """Refill tokens based on elapsed time."""
        now = self._clock()
        elapsed = now - self._last_refill
        self._tokens = min(self._capacity, self._tokens + elapsed * self._refill_rate)
        self._last_refill = now

    def consume(self, tokens: int = 1) -> bool:
        """Try to consume tokens.

        Args:
            tokens: Number of tokens to consume

        Returns:
            True if tokens available, False if exhausted
        """
        self._refill()
        if self._tokens >= tokens:
            self._tokens -= tokens
            return True
        return False


class RateLimiter:
    """Rate limiter managing multiple principals with separate read/write limits."""

    def __init__(
        self,
        read_per_min: int,
        write_per_min: int,
        clock: Callable[[], float] = time.monotonic,
        max_principals: int = 1000,
    ) -> None:
        """Initialize rate limiter.

        Args:
            read_per_min: Read operations per minute per principal
            write_per_min: Write operations per minute per principal
            clock: Clock function
            max_principals: Maximum principals to track (LRU eviction)
        """
        self._read_rate = read_per_min / 60.0  # Convert to per-second
        self._write_rate = write_per_min / 60.0
        self._clock = clock
        self._max_principals = max_principals
        self._buckets: OrderedDict[str, tuple[TokenBucket, TokenBucket]] = OrderedDict()
        self._lock = asyncio.Lock()

    def _get_buckets(self, principal: str) -> tuple[TokenBucket, TokenBucket]:
        """Get or create token buckets for a principal."""
        if principal in self._buckets:
            # Move to end (LRU)
            self._buckets.move_to_end(principal)
            return self._buckets[principal]

        # Create new buckets
        read_bucket = TokenBucket(int(self._read_rate * 60), self._read_rate, self._clock)
        write_bucket = TokenBucket(int(self._write_rate * 60), self._write_rate, self._clock)
        self._buckets[principal] = (read_bucket, write_bucket)

        # Evict oldest if over limit
        if len(self._buckets) > self._max_principals:
            self._buckets.popitem(last=False)

        return read_bucket, write_bucket

    def check(self, principal: str, *, write: bool = False) -> None:
        """Check if request is allowed.

        Args:
            principal: Principal identifier
            write: True for write-tier operations, False for read

        Raises:
            RateLimited: If rate limit exceeded
        """
        read_bucket, write_bucket = self._get_buckets(principal)

        # Check read bucket (always)
        if not read_bucket.consume():
            raise RateLimited(
                f"Rate limit exceeded for principal {principal!r}. "
                "Too many requests in the last minute."
            )

        # Check write bucket if applicable
        if write and not write_bucket.consume():
            raise RateLimited(
                f"Write rate limit exceeded for principal {principal!r}. "
                "Too many write operations in the last minute."
            )
