"""Tests for secret redaction."""

import pytest

from patchfort.redact import redact, REDACTED


class TestRedact:
    """Tests for redact function."""
    
    def test_redact_github_classic_token(self):
        """Test classic PAT redaction."""
        token = "ghp_" + "A" * 36
        text = f"Token: {token}"
        result = redact(text)
        assert token not in result
        assert REDACTED in result
    
    def test_redact_oauth_token(self):
        """Test OAuth token redaction."""
        token = "gho_" + "B" * 36
        text = f"OAuth: {token}"
        result = redact(text)
        assert token not in result
    
    def test_redact_user_to_server_token(self):
        """Test user-to-server token redaction."""
        token = "ghu_" + "C" * 36
        text = f"Token: {token}"
        result = redact(text)
        assert token not in result
    
    def test_redact_server_to_server_token(self):
        """Test server-to-server token redaction."""
        token = "ghs_" + "D" * 36
        text = f"Token: {token}"
        result = redact(text)
        assert token not in result
    
    def test_redact_refresh_token(self):
        """Test refresh token redaction."""
        token = "ghr_" + "E" * 36
        text = f"Token: {token}"
        result = redact(text)
        assert token not in result
    
    def test_redact_fine_grained_pat(self):
        """Test fine-grained PAT redaction."""
        token = "github_pat_" + "F" * 55
        text = f"Token: {token}"
        result = redact(text)
        assert token not in result
    
    def test_redact_authorization_header(self):
        """Test Authorization header redaction."""
        text = "Authorization: Bearer secrettoken123"
        result = redact(text)
        assert "secrettoken123" not in result
        assert "Authorization:" in result
        assert REDACTED in result
    
    def test_redact_extra_secrets(self):
        """Test extra secrets are redacted."""
        secret = "my_super_secret_value_12345"
        text = f"Secret: {secret}"
        result = redact(text, extra_secrets=(secret,))
        assert secret not in result
        assert REDACTED in result
    
    def test_redact_short_secrets_ignored(self):
        """Test secrets < 8 chars are not redacted."""
        secret = "short"
        text = f"Value: {secret}"
        result = redact(text, extra_secrets=(secret,))
        assert secret in result  # Not redacted
    
    def test_redact_in_json(self):
        """Test redaction works in JSON."""
        token = "ghp_" + "X" * 36
        text = f'{{"token": "{token}", "user": "test"}}'
        result = redact(text)
        assert token not in result
        assert REDACTED in result
    
    def test_redact_in_url(self):
        """Test redaction works in URLs."""
        token = "ghp_" + "Y" * 36
        text = f"https://api.github.com/?token={token}"
        result = redact(text)
        assert token not in result
    
    def test_redact_multiline(self):
        """Test redaction works across multiple lines."""
        token = "ghp_" + "Z" * 36
        text = f"Line 1\nToken: {token}\nLine 3"
        result = redact(text)
        assert token not in result
        assert "Line 1" in result
        assert "Line 3" in result
    
    def test_redact_idempotent(self):
        """Test redaction is idempotent."""
        token = "ghp_" + "A" * 36
        text = f"Token: {token}"
        
        result1 = redact(text)
        result2 = redact(result1)
        
        assert result1 == result2
    
    def test_redact_no_secrets(self):
        """Test text with no secrets is unchanged."""
        text = "This is normal text without secrets"
        result = redact(text)
        assert result == text
    
    def test_redact_multiple_secrets(self):
        """Test multiple secrets in one text."""
        token1 = "ghp_" + "A" * 36
        token2 = "gho_" + "B" * 36
        text = f"Token1: {token1}\nToken2: {token2}"
        result = redact(text)
        assert token1 not in result
        assert token2 not in result
        assert result.count(REDACTED) == 2
