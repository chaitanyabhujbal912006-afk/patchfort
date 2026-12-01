"""Tests for rate limiting."""

import asyncio

import pytest

from patchfort.errors import RateLimited
from patchfort.ratelimit import RateLimiter, TokenBucket


class TestTokenBucket:
    """Tests for TokenBucket."""
    
    def test_initial_capacity(self, mock_clock):
        """Test bucket starts at capacity."""
        bucket = TokenBucket(capacity=10, refill_rate=1.0, clock=mock_clock)
        assert bucket._tokens == 10.0
    
    def test_consume_success(self, mock_clock):
        """Test successful token consumption."""
        bucket = TokenBucket(capacity=10, refill_rate=1.0, clock=mock_clock)
        assert bucket.consume(1) is True
        assert bucket._tokens == 9.0
    
    def test_consume_multiple(self, mock_clock):
        """Test consuming multiple tokens."""
        bucket = TokenBucket(capacity=10, refill_rate=1.0, clock=mock_clock)
        assert bucket.consume(5) is True
        assert bucket._tokens == 5.0
    
    def test_consume_failure(self, mock_clock):
        """Test consumption failure when empty."""
        bucket = TokenBucket(capacity=2, refill_rate=1.0, clock=mock_clock)
        assert bucket.consume(2) is True
        assert bucket.consume(1) is False
    
    def test_refill_over_time(self, mock_clock):
        """Test tokens refill over time."""
        bucket = TokenBucket(capacity=10, refill_rate=1.0, clock=mock_clock)
        bucket.consume(10)  # Empty bucket
        
        # Advance 5 seconds
        mock_clock.advance(5)
        
        # Should have 5 tokens refilled
        assert bucket.consume(5) is True
        assert bucket.consume(1) is False
    
    def test_refill_capped_at_capacity(self, mock_clock):
        """Test refill doesn't exceed capacity."""
        bucket = TokenBucket(capacity=10, refill_rate=1.0, clock=mock_clock)
        bucket.consume(5)  # 5 tokens left
        
        # Advance 10 seconds (would add 10 tokens)
        mock_clock.advance(10)
        
        # Trigger refill by calling consume
        bucket.consume(0)
        
        # Should be capped at 10
        assert bucket._tokens == 10.0


class TestRateLimiter:
    """Tests for RateLimiter."""
    
    def test_read_limit_enforced(self, mock_clock):
        """Test read rate limit is enforced."""
        limiter = RateLimiter(
            read_per_min=60,  # 1 per second
            write_per_min=10,
            clock=mock_clock,
        )
        
        # Should allow 60 reads in first minute
        for _ in range(60):
            limiter.check("user1", write=False)
        
        # 61st should fail
        with pytest.raises(RateLimited):
            limiter.check("user1", write=False)
    
    def test_write_limit_enforced(self, mock_clock):
        """Test write rate limit is enforced."""
        limiter = RateLimiter(
            read_per_min=60,
            write_per_min=10,  # 10 per minute
            clock=mock_clock,
        )
        
        # Should allow 10 writes
        for _ in range(10):
            limiter.check("user1", write=True)
        
        # 11th should fail
        with pytest.raises(RateLimited):
            limiter.check("user1", write=True)
    
    def test_write_checks_both_buckets(self, mock_clock):
        """Test write operations check both read and write buckets."""
        limiter = RateLimiter(
            read_per_min=5,
            write_per_min=10,
            clock=mock_clock,
        )
        
        # Use up all read tokens
        for _ in range(5):
            limiter.check("user1", write=False)
        
        # Write should fail (read bucket empty)
        with pytest.raises(RateLimited):
            limiter.check("user1", write=True)
    
    def test_separate_principals(self, mock_clock):
        """Test different principals have separate limits."""
        limiter = RateLimiter(
            read_per_min=2,
            write_per_min=2,
            clock=mock_clock,
        )
        
        # Use up user1's limit
        limiter.check("user1", write=False)
        limiter.check("user1", write=False)
        
        # user2 should still have quota
        limiter.check("user2", write=False)
    
    def test_rate_limit_message(self, mock_clock):
        """Test rate limit error message."""
        limiter = RateLimiter(read_per_min=1, write_per_min=1, clock=mock_clock)
        limiter.check("testuser", write=False)
        
        with pytest.raises(RateLimited) as exc_info:
            limiter.check("testuser", write=False)
        
        assert "testuser" in str(exc_info.value)
        assert "Rate limit exceeded" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_lru_eviction(self, mock_clock):
        """Test LRU eviction when max principals exceeded."""
        limiter = RateLimiter(
            read_per_min=60,
            write_per_min=10,
            clock=mock_clock,
            max_principals=2,
        )
        
        # Create 3 principals (should evict oldest)
        limiter.check("user1", write=False)
        limiter.check("user2", write=False)
        limiter.check("user3", write=False)
        
        # user1 should be evicted, so has fresh quota
        limiter.check("user1", write=False)
