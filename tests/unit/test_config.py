"""Tests for configuration loading and validation."""

import pytest
from pydantic import ValidationError

from patchfort.config import Settings, Tier


def test_settings_minimum_config(monkeypatch):
    """Test minimum valid configuration."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
    
    settings = Settings()
    assert settings.github_token.get_secret_value().startswith("ghp_")
    assert settings.allowed_repos == "owner/repo"
    assert settings.tiers == "read"
    assert Tier.READ in settings.tier_set


def test_settings_tier_parsing(monkeypatch):
    """Test tier parsing and normalization."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
    monkeypatch.setenv("GHTRIAGE_TIERS", "triage,write")
    monkeypatch.setenv("GHTRIAGE_HANDLE_SECRET", "a" * 64)
    
    settings = Settings()
    tiers = settings.tier_set
    
    # READ is always included
    assert Tier.READ in tiers
    assert Tier.TRIAGE in tiers
    assert Tier.WRITE in tiers


def test_settings_repo_patterns(monkeypatch):
    """Test repository pattern parsing."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner1/repo1,owner2/*,Owner3/Repo3")
    
    settings = Settings()
    patterns = settings.repo_patterns
    
    assert "owner1/repo1" in patterns
    assert "owner2/*" in patterns
    assert "owner3/repo3" in patterns  # Lowercased


def test_settings_missing_token():
    """Test that missing token raises error."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(allowed_repos="owner/repo")
    
    assert "github_token" in str(exc_info.value).lower()


def test_settings_missing_repos(monkeypatch):
    """Test that missing repos raises error."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    
    with pytest.raises(ValidationError) as exc_info:
        Settings()
    
    assert "allowed_repos" in str(exc_info.value).lower()


def test_settings_invalid_repo_pattern(monkeypatch):
    """Test invalid repository patterns are rejected."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "../escape")
    
    with pytest.raises(ValueError) as exc_info:
        Settings()
    
    assert "Invalid repo pattern" in str(exc_info.value)


def test_settings_handle_secret_required_for_triage(monkeypatch):
    """Test handle secret is required for triage tier."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
    monkeypatch.setenv("GHTRIAGE_TIERS", "read,triage")
    
    with pytest.raises(ValueError) as exc_info:
        Settings()
    
    assert "HANDLE_SECRET" in str(exc_info.value)


def test_settings_handle_secret_too_short(monkeypatch):
    """Test handle secret must be >= 32 bytes."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
    monkeypatch.setenv("GHTRIAGE_TIERS", "read,triage")
    monkeypatch.setenv("GHTRIAGE_HANDLE_SECRET", "short")
    
    with pytest.raises(ValueError) as exc_info:
        Settings()
    
    assert ">= 32 bytes" in str(exc_info.value)


def test_settings_http_requires_bearer_tokens(monkeypatch):
    """Test HTTP transport requires bearer tokens."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
    monkeypatch.setenv("GHTRIAGE_TRANSPORT", "http")
    
    with pytest.raises(ValueError) as exc_info:
        Settings()
    
    assert "BEARER_TOKENS" in str(exc_info.value)


def test_settings_http_bearer_tokens_parsing(monkeypatch):
    """Test HTTP bearer token parsing."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
    monkeypatch.setenv("GHTRIAGE_TRANSPORT", "http")
    monkeypatch.setenv("GHTRIAGE_HTTP_BEARER_TOKENS", "token1" + "x" * 26 + ",token2" + "y" * 26)
    
    settings = Settings()
    tokens = settings.bearer_tokens
    
    assert len(tokens) == 2
    assert tokens[0].startswith("token1")
    assert tokens[1].startswith("token2")


def test_settings_link_hosts_parsing(monkeypatch):
    """Test link hosts parsing."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
    monkeypatch.setenv("GHTRIAGE_COMMENT_LINK_HOSTS", "github.com,gitlab.com")
    
    settings = Settings()
    hosts = settings.link_hosts
    
    assert "github.com" in hosts
    assert "gitlab.com" in hosts


def test_settings_insecure_api_url_rejected(monkeypatch):
    """Test that http:// API URLs are rejected (except localhost)."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
    monkeypatch.setenv("GHTRIAGE_GITHUB_API_URL", "http://evil.com")
    
    with pytest.raises(ValueError) as exc_info:
        Settings()
    
    assert "https://" in str(exc_info.value)


def test_settings_localhost_http_allowed(monkeypatch):
    """Test that http://localhost is allowed for testing."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
    monkeypatch.setenv("GHTRIAGE_GITHUB_API_URL", "http://localhost:8080")
    
    settings = Settings()
    assert settings.github_api_url == "http://localhost:8080"


def test_settings_field_constraints(monkeypatch):
    """Test field constraint validation."""
    monkeypatch.setenv("GHTRIAGE_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GHTRIAGE_ALLOWED_REPOS", "owner/repo")
    
    # Test valid constraints
    monkeypatch.setenv("GHTRIAGE_HANDLE_TTL_SECONDS", "300")
    monkeypatch.setenv("GHTRIAGE_MAX_OUTPUT_CHARS", "10000")
    monkeypatch.setenv("GHTRIAGE_RATE_LIMIT_PER_MIN", "120")
    
    settings = Settings()
    assert settings.handle_ttl_seconds == 300
    assert settings.max_output_chars == 10000
    assert settings.rate_limit_per_min == 120


def test_tier_enum():
    """Test Tier enum values."""
    assert Tier.READ == "read"
    assert Tier.TRIAGE == "triage"
    assert Tier.WRITE == "write"
    
    # Can create from string
    assert Tier("read") == Tier.READ
    assert Tier("triage") == Tier.TRIAGE
    assert Tier("write") == Tier.WRITE
