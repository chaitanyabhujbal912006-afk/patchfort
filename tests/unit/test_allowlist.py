"""Tests for repository allowlist policy."""

import pytest

from patchfort.allowlist import RepoPolicy, normalize_repo
from patchfort.errors import RepoNotAllowed, ValidationFailed


class TestNormalizeRepo:
    """Tests for normalize_repo function."""
    
    def test_valid_repo(self):
        """Test valid repository names."""
        assert normalize_repo("owner/repo") == "owner/repo"
        assert normalize_repo("my-org/my-repo") == "my-org/my-repo"
        assert normalize_repo("User123/Project_456") == "user123/project_456"
    
    def test_case_normalization(self):
        """Test case-insensitive normalization."""
        assert normalize_repo("Owner/Repo") == "owner/repo"
        assert normalize_repo("UPPER/CASE") == "upper/case"
        assert normalize_repo("MixedCase/RepoName") == "mixedcase/reponame"
    
    def test_whitespace_stripped(self):
        """Test whitespace is stripped."""
        assert normalize_repo("  owner/repo  ") == "owner/repo"
        assert normalize_repo("owner/repo\n") == "owner/repo"
    
    def test_invalid_format(self):
        """Test invalid repository formats are rejected."""
        with pytest.raises(ValidationFailed):
            normalize_repo("no-slash")
        
        with pytest.raises(ValidationFailed):
            normalize_repo("too/many/slashes")
        
        with pytest.raises(ValidationFailed):
            normalize_repo("")
    
    def test_path_traversal_rejected(self):
        """Test path traversal attempts are rejected."""
        with pytest.raises(ValidationFailed):
            normalize_repo("../etc/passwd")
        
        with pytest.raises(ValidationFailed):
            normalize_repo("owner/../other")
        
        with pytest.raises(ValidationFailed):
            normalize_repo("./local")
    
    def test_url_shaped_input_rejected(self):
        """Test URL-shaped input is rejected."""
        with pytest.raises(ValidationFailed):
            normalize_repo("https://github.com/owner/repo")
        
        with pytest.raises(ValidationFailed):
            normalize_repo("git@github.com:owner/repo")
    
    def test_long_segments_rejected(self):
        """Test segments over 100 chars are rejected."""
        long_name = "x" * 101
        with pytest.raises(ValidationFailed):
            normalize_repo(f"{long_name}/repo")
        
        with pytest.raises(ValidationFailed):
            normalize_repo(f"owner/{long_name}")
    
    def test_unicode_lookalikes_rejected(self):
        """Test Unicode lookalikes are rejected (ASCII only)."""
        # Cyrillic 'о' looks like Latin 'o'
        with pytest.raises(ValidationFailed):
            normalize_repo("оwner/repo")  # First char is Cyrillic


class TestRepoPolicy:
    """Tests for RepoPolicy class."""
    
    def test_exact_match(self):
        """Test exact repository matching."""
        policy = RepoPolicy(("owner/repo1", "owner/repo2"))
        
        assert policy.check("owner/repo1") == "owner/repo1"
        assert policy.check("owner/repo2") == "owner/repo2"
    
    def test_exact_match_case_insensitive(self):
        """Test exact matches are case-insensitive."""
        policy = RepoPolicy(("owner/repo",))
        
        assert policy.check("Owner/Repo") == "owner/repo"
        assert policy.check("OWNER/REPO") == "owner/repo"
    
    def test_wildcard_match(self):
        """Test wildcard owner matching."""
        policy = RepoPolicy(("owner/*",))
        
        assert policy.check("owner/repo1") == "owner/repo1"
        assert policy.check("owner/repo2") == "owner/repo2"
        assert policy.check("owner/anything") == "owner/anything"
    
    def test_wildcard_case_insensitive(self):
        """Test wildcard matches are case-insensitive."""
        policy = RepoPolicy(("owner/*",))
        
        assert policy.check("Owner/Repo") == "owner/repo"
        assert policy.check("OWNER/anything") == "owner/anything"
    
    def test_mixed_patterns(self):
        """Test mix of exact and wildcard patterns."""
        policy = RepoPolicy(("org1/*", "org2/specific", "org3/another"))
        
        assert policy.check("org1/anything") == "org1/anything"
        assert policy.check("org2/specific") == "org2/specific"
        assert policy.check("org3/another") == "org3/another"
    
    def test_repo_not_allowed(self):
        """Test disallowed repositories raise error."""
        policy = RepoPolicy(("allowed/repo",))
        
        with pytest.raises(RepoNotAllowed) as exc_info:
            policy.check("other/repo")
        
        assert "not permitted" in str(exc_info.value)
    
    def test_wildcard_does_not_match_other_owner(self):
        """Test wildcard only matches its owner."""
        policy = RepoPolicy(("owner1/*",))
        
        with pytest.raises(RepoNotAllowed):
            policy.check("owner2/repo")
    
    def test_error_message_same_for_nonexistent(self):
        """Test error message doesn't reveal if repo exists."""
        policy = RepoPolicy(("allowed/repo",))
        
        # Should get same error whether repo exists or not
        with pytest.raises(RepoNotAllowed) as exc1:
            policy.check("disallowed/repo")
        
        with pytest.raises(RepoNotAllowed) as exc2:
            policy.check("other/repo")
        
        assert str(exc1.value) == str(exc2.value)
    
    def test_empty_policy(self):
        """Test policy with no patterns."""
        policy = RepoPolicy(())
        
        with pytest.raises(RepoNotAllowed):
            policy.check("any/repo")
    
    def test_invalid_repo_format_raises_validation_error(self):
        """Test invalid formats raise ValidationFailed, not RepoNotAllowed."""
        policy = RepoPolicy(("owner/repo",))
        
        with pytest.raises(ValidationFailed):
            policy.check("invalid-format")
        
        with pytest.raises(ValidationFailed):
            policy.check("../traversal")
