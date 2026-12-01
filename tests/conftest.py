"""Pytest configuration and shared fixtures."""

import pytest


@pytest.fixture
def mock_clock():
    """Mockable clock for time-dependent tests."""
    class Clock:
        def __init__(self):
            self.time = 1000000.0
        
        def __call__(self):
            return self.time
        
        def advance(self, seconds):
            self.time += seconds
    
    return Clock()


@pytest.fixture
def test_settings_dict():
    """Base settings for testing."""
    return {
        "GHTRIAGE_GITHUB_TOKEN": "ghp_test1234567890123456789012345678901234",
        "GHTRIAGE_ALLOWED_REPOS": "test/repo1,test/repo2",
        "GHTRIAGE_TIERS": "read",
        "GHTRIAGE_GITHUB_API_URL": "https://api.github.com",
    }


@pytest.fixture
def test_settings_with_handles(test_settings_dict):
    """Settings with write tiers enabled."""
    return {
        **test_settings_dict,
        "GHTRIAGE_TIERS": "read,triage,write",
        "GHTRIAGE_HANDLE_SECRET": "0" * 64,  # 64 hex chars = 32 bytes
    }


@pytest.fixture
def sample_issue_response():
    """Sample GitHub issue API response."""
    return {
        "number": 123,
        "title": "Test issue",
        "state": "open",
        "user": {"login": "testuser"},
        "labels": [
            {"name": "bug", "color": "d73a4a"},
            {"name": "help wanted", "color": "008672"}
        ],
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-02T00:00:00Z",
        "comments": 5,
        "body": "This is the issue body",
        "html_url": "https://github.com/test/repo1/issues/123",
    }


@pytest.fixture
def sample_pr_response():
    """Sample GitHub pull request API response."""
    return {
        "number": 456,
        "title": "Test PR",
        "state": "open",
        "draft": False,
        "merged": False,
        "user": {"login": "contributor"},
        "base": {"ref": "main"},
        "head": {"ref": "feature-branch"},
        "additions": 100,
        "deletions": 50,
        "changed_files": 5,
        "labels": [],
        "created_at": "2024-01-03T00:00:00Z",
        "updated_at": "2024-01-04T00:00:00Z",
        "body": "This is the PR description",
        "html_url": "https://github.com/test/repo1/pull/456",
    }
