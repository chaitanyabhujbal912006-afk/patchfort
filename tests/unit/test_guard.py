"""Tests for Guard security choke point."""

import pytest

from patchfort.allowlist import RepoPolicy
from patchfort.audit import AuditLogger
from patchfort.config import Settings, Tier
from patchfort.errors import InternalError, RateLimited, RepoNotAllowed, TierDisabled
from patchfort.guard import Guard
from patchfort.ratelimit import RateLimiter


class TestGuard:
    """Tests for Guard.run."""
    
    @pytest.fixture
    def settings_read_only(self, monkeypatch):
        """Settings with only read tier."""
        monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
        monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
        monkeypatch.setenv("GHTRIAGE_TIERS", "read")
        return Settings()
    
    @pytest.fixture
    def guard(self, settings_read_only):
        """Guard instance for testing."""
        policy = RepoPolicy(settings_read_only.repo_patterns)
        limiter = RateLimiter(60, 10)
        audit = AuditLogger(None, secrets=())
        return Guard(settings_read_only, policy, limiter, audit)
    
    @pytest.mark.asyncio
    async def test_tier_check_fails_for_disabled_tier(self, guard):
        """Test tier check raises TierDisabled for disabled tier."""
        async def fn(repo):
            return "success"
        
        with pytest.raises(TierDisabled):
            await guard.run(
                tool="test_tool",
                tier=Tier.TRIAGE,
                principal="user1",
                repo=None,
                number=None,
                fn=fn,
            )
    
    @pytest.mark.asyncio
    async def test_tier_check_passes_for_enabled_tier(self, guard):
        """Test tier check passes for enabled tier."""
        async def fn(repo):
            return "success"
        
        result = await guard.run(
            tool="test_tool",
            tier=Tier.READ,
            principal="user1",
            repo=None,
            number=None,
            fn=fn,
        )
        
        assert result == "success"
    
    @pytest.mark.asyncio
    async def test_repo_check_passes_for_allowed_repo(self, guard):
        """Test repo check passes for allowed repo."""
        async def fn(repo):
            assert repo == "owner/repo"
            return "success"
        
        result = await guard.run(
            tool="test_tool",
            tier=Tier.READ,
            principal="user1",
            repo="owner/repo",
            number=123,
            fn=fn,
        )
        
        assert result == "success"
    
    @pytest.mark.asyncio
    async def test_repo_check_fails_for_disallowed_repo(self, guard):
        """Test repo check raises RepoNotAllowed for disallowed repo."""
        async def fn(repo):
            return "success"
        
        with pytest.raises(RepoNotAllowed):
            await guard.run(
                tool="test_tool",
                tier=Tier.READ,
                principal="user1",
                repo="other/repo",
                number=123,
                fn=fn,
            )
    
    @pytest.mark.asyncio
    async def test_repo_normalized_before_fn(self, guard):
        """Test repository is normalized before passing to fn."""
        async def fn(repo):
            # Should receive normalized (lowercase) repo
            assert repo == "owner/repo"
            return "success"
        
        result = await guard.run(
            tool="test_tool",
            tier=Tier.READ,
            principal="user1",
            repo="Owner/Repo",  # Mixed case
            number=123,
            fn=fn,
        )
        
        assert result == "success"
    
    @pytest.mark.asyncio
    async def test_rate_limit_enforced(self, monkeypatch):
        """Test rate limiting is enforced."""
        monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
        monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
        monkeypatch.setenv("GHTRIAGE_TIERS", "read")
        monkeypatch.setenv("GHTRIAGE_RATE_LIMIT_PER_MIN", "2")
        
        settings = Settings()
        policy = RepoPolicy(settings.repo_patterns)
        limiter = RateLimiter(2, 1)  # Very low limit
        audit = AuditLogger(None, secrets=())
        guard = Guard(settings, policy, limiter, audit)
        
        async def fn(repo):
            return "success"
        
        # First two should pass
        await guard.run(tool="t", tier=Tier.READ, principal="user1", repo=None, number=None, fn=fn)
        await guard.run(tool="t", tier=Tier.READ, principal="user1", repo=None, number=None, fn=fn)
        
        # Third should be rate limited
        with pytest.raises(RateLimited):
            await guard.run(tool="t", tier=Tier.READ, principal="user1", repo=None, number=None, fn=fn)
    
    @pytest.mark.asyncio
    async def test_unexpected_exception_wrapped(self, guard):
        """Test unexpected exceptions are wrapped as InternalError."""
        async def fn(repo):
            raise ValueError("Unexpected error")
        
        with pytest.raises(InternalError) as exc_info:
            await guard.run(
                tool="test_tool",
                tier=Tier.READ,
                principal="user1",
                repo=None,
                number=None,
                fn=fn,
            )
        
        assert "Internal error" in str(exc_info.value)
        assert "Unexpected error" not in str(exc_info.value)  # Not leaked
    
    @pytest.mark.asyncio
    async def test_known_error_passed_through(self, guard):
        """Test known GhTriageError is passed through."""
        from patchfort.errors import ValidationFailed
        
        async def fn(repo):
            raise ValidationFailed("Test validation error")
        
        with pytest.raises(ValidationFailed) as exc_info:
            await guard.run(
                tool="test_tool",
                tier=Tier.READ,
                principal="user1",
                repo=None,
                number=None,
                fn=fn,
            )
        
        assert "Test validation error" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_audit_log_written_on_success(self, guard):
        """Test audit log is written on success."""
        # Replace audit with capturable version
        import sys
        from io import StringIO
        
        old_stderr = sys.stderr
        sys.stderr = StringIO()
        
        try:
            guard._audit = AuditLogger(None, secrets=())
            
            async def fn(repo):
                return "success"
            
            await guard.run(
                tool="test_tool",
                tier=Tier.READ,
                principal="user1",
                repo=None,
                number=None,
                fn=fn,
            )
            
            output = sys.stderr.getvalue()
            assert "test_tool" in output
            assert "ok" in output
        finally:
            sys.stderr = old_stderr
    
    @pytest.mark.asyncio
    async def test_audit_log_written_on_failure(self, guard):
        """Test audit log is written even on failure."""
        import sys
        from io import StringIO
        
        old_stderr = sys.stderr
        sys.stderr = StringIO()
        
        try:
            guard._audit = AuditLogger(None, secrets=())
            
            async def fn(repo):
                raise ValueError("error")
            
            with pytest.raises(InternalError):
                await guard.run(
                    tool="test_tool",
                    tier=Tier.READ,
                    principal="user1",
                    repo=None,
                    number=None,
                    fn=fn,
                )
            
            output = sys.stderr.getvalue()
            assert "test_tool" in output
            assert "error" in output or "INTERNAL" in output
        finally:
            sys.stderr = old_stderr
    
    @pytest.mark.asyncio
    async def test_ordering_tier_rate_limit_repo(self, monkeypatch):
        """Test checks happen in correct order: tier → rate limit → repo."""
        monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
        monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
        monkeypatch.setenv("GHTRIAGE_TIERS", "read")
        monkeypatch.setenv("GHTRIAGE_RATE_LIMIT_PER_MIN", "1")
        
        settings = Settings()
        policy = RepoPolicy(settings.repo_patterns)
        limiter = RateLimiter(1, 1)
        audit = AuditLogger(None, secrets=())
        guard = Guard(settings, policy, limiter, audit)
        
        # Use up rate limit
        async def fn(repo):
            return "success"
        
        await guard.run(tool="t", tier=Tier.READ, principal="user1", repo=None, number=None, fn=fn)
        
        # Now tier check should happen first (before rate limit)
        # Even though rate limit is exhausted, tier check comes first
        with pytest.raises(TierDisabled):
            await guard.run(
                tool="t",
                tier=Tier.TRIAGE,  # Disabled tier
                principal="user1",
                repo=None,
                number=None,
                fn=fn,
            )
    
    @pytest.mark.asyncio
    async def test_denied_vs_error_classification(self, guard):
        """Test denied vs error classification."""
        import sys
        from io import StringIO
        
        old_stderr = sys.stderr
        sys.stderr = StringIO()
        
        try:
            guard._audit = AuditLogger(None, secrets=())
            
            # RepoNotAllowed should be "denied"
            async def fn1(repo):
                raise RepoNotAllowed("Not allowed")
            
            try:
                await guard.run(tool="t", tier=Tier.READ, principal="u", repo=None, number=None, fn=fn1)
            except RepoNotAllowed:
                pass
            
            output1 = sys.stderr.getvalue()
            assert "denied" in output1
            
            # Reset
            sys.stderr = StringIO()
            guard._audit = AuditLogger(None, secrets=())
            
            # ValidationFailed should be "error"
            from patchfort.errors import ValidationFailed
            
            async def fn2(repo):
                raise ValidationFailed("Invalid")
            
            try:
                await guard.run(tool="t", tier=Tier.READ, principal="u", repo=None, number=None, fn=fn2)
            except ValidationFailed:
                pass
            
            output2 = sys.stderr.getvalue()
            assert "error" in output2
        finally:
            sys.stderr = old_stderr
