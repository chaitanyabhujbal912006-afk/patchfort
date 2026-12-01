"""Tests for error hierarchy."""

import pytest

from patchfort.errors import (
    GhTriageError,
    HandleExpired,
    HandleReplayed,
    InternalError,
    InvalidHandle,
    NotFound,
    RateLimited,
    RepoNotAllowed,
    TierDisabled,
    Unauthorized,
    UpstreamError,
    ValidationFailed,
)


def test_base_error():
    """Test base GhTriageError."""
    err = GhTriageError("test message")
    assert str(err) == "test message"
    assert err.message == "test message"
    assert err.code == "ERROR"


def test_validation_failed():
    """Test ValidationFailed error."""
    err = ValidationFailed("Invalid input")
    assert err.code == "VALIDATION_ERROR"
    assert err.message == "Invalid input"


def test_repo_not_allowed():
    """Test RepoNotAllowed error."""
    err = RepoNotAllowed("Repo not in allowlist")
    assert err.code == "REPO_NOT_ALLOWED"


def test_tier_disabled():
    """Test TierDisabled error."""
    err = TierDisabled("Tier not enabled")
    assert err.code == "TIER_DISABLED"


def test_unauthorized():
    """Test Unauthorized error."""
    err = Unauthorized("Auth failed")
    assert err.code == "UNAUTHORIZED"


def test_not_found():
    """Test NotFound error."""
    err = NotFound("Resource not found")
    assert err.code == "NOT_FOUND"


def test_rate_limited():
    """Test RateLimited error."""
    err = RateLimited("Too many requests")
    assert err.code == "RATE_LIMITED"


def test_upstream_error():
    """Test UpstreamError."""
    err = UpstreamError("GitHub API error")
    assert err.code == "UPSTREAM_ERROR"


def test_invalid_handle():
    """Test InvalidHandle error."""
    err = InvalidHandle("Handle is invalid")
    assert err.code == "INVALID_HANDLE"


def test_handle_expired():
    """Test HandleExpired error."""
    err = HandleExpired("Handle has expired")
    assert err.code == "HANDLE_EXPIRED"


def test_handle_replayed():
    """Test HandleReplayed error."""
    err = HandleReplayed("Handle already used")
    assert err.code == "HANDLE_REPLAYED"


def test_internal_error():
    """Test InternalError."""
    err = InternalError("Internal error")
    assert err.code == "INTERNAL"


def test_error_inheritance():
    """Test that all errors inherit from GhTriageError."""
    errors = [
        ValidationFailed("test"),
        RepoNotAllowed("test"),
        TierDisabled("test"),
        Unauthorized("test"),
        NotFound("test"),
        RateLimited("test"),
        UpstreamError("test"),
        InvalidHandle("test"),
        HandleExpired("test"),
        HandleReplayed("test"),
        InternalError("test"),
    ]
    
    for err in errors:
        assert isinstance(err, GhTriageError)
        assert isinstance(err, Exception)
        assert err.code != "ERROR"  # Each has its own code
