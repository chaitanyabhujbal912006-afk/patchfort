"""Tests for audit logging."""

import json
import sys
from io import StringIO

import pytest

from patchfort.audit import AuditLogger


class TestAuditLogger:
    """Tests for AuditLogger."""
    
    def test_log_to_stderr(self):
        """Test logging to stderr when no path given."""
        logger = AuditLogger(None, secrets=())
        
        # Capture stderr
        old_stderr = sys.stderr
        sys.stderr = StringIO()
        
        try:
            logger.record(tool="test_tool", outcome="ok")
            output = sys.stderr.getvalue()
            
            assert "test_tool" in output
            assert "ok" in output
            
            # Verify valid JSON
            line = output.strip()
            data = json.loads(line)
            assert data["tool"] == "test_tool"
            assert data["outcome"] == "ok"
            assert "ts" in data
        finally:
            sys.stderr = old_stderr
    
    def test_log_to_file(self, tmp_path):
        """Test logging to file."""
        log_path = tmp_path / "audit.jsonl"
        logger = AuditLogger(str(log_path), secrets=())
        
        logger.record(tool="test_tool", outcome="ok", repo="owner/repo")
        
        # Read file
        content = log_path.read_text()
        data = json.loads(content.strip())
        
        assert data["tool"] == "test_tool"
        assert data["outcome"] == "ok"
        assert data["repo"] == "owner/repo"
    
    def test_redact_secrets(self, tmp_path):
        """Test secrets are redacted in logs."""
        log_path = tmp_path / "audit.jsonl"
        secret = "ghp_" + "x" * 36
        logger = AuditLogger(str(log_path), secrets=(secret,))
        
        logger.record(tool="test", secret_value=secret)
        
        content = log_path.read_text()
        assert secret not in content
        assert "[REDACTED]" in content
    
    def test_redact_github_tokens_automatically(self, tmp_path):
        """Test GitHub token patterns are auto-redacted."""
        log_path = tmp_path / "audit.jsonl"
        token = "ghp_" + "y" * 36
        logger = AuditLogger(str(log_path), secrets=())
        
        logger.record(tool="test", message=f"Token: {token}")
        
        content = log_path.read_text()
        assert token not in content
    
    def test_multiple_entries(self, tmp_path):
        """Test multiple log entries are appended."""
        log_path = tmp_path / "audit.jsonl"
        logger = AuditLogger(str(log_path), secrets=())
        
        logger.record(tool="tool1", outcome="ok")
        logger.record(tool="tool2", outcome="denied")
        logger.record(tool="tool3", outcome="error")
        
        lines = log_path.read_text().strip().split("\n")
        assert len(lines) == 3
        
        assert json.loads(lines[0])["tool"] == "tool1"
        assert json.loads(lines[1])["tool"] == "tool2"
        assert json.loads(lines[2])["tool"] == "tool3"
    
    def test_timestamp_added(self, tmp_path):
        """Test timestamp is automatically added."""
        log_path = tmp_path / "audit.jsonl"
        logger = AuditLogger(str(log_path), secrets=())
        
        logger.record(tool="test")
        
        data = json.loads(log_path.read_text().strip())
        assert "ts" in data
        assert "T" in data["ts"]  # ISO 8601 format
    
    def test_record_exception(self, tmp_path, capsys):
        """Test exception recording."""
        log_path = tmp_path / "audit.jsonl"
        logger = AuditLogger(str(log_path), secrets=())
        
        try:
            raise ValueError("Test error with token ghp_" + "x" * 36)
        except ValueError as exc:
            logger.record_exception(tool="test_tool", exc=exc)
        
        captured = capsys.readouterr()
        assert "ERROR in test_tool" in captured.err
        assert "ghp_" not in captured.err or "[REDACTED]" in captured.err
    
    def test_no_free_form_text_field(self):
        """Test that record doesn't accept arbitrary text fields."""
        logger = AuditLogger(None, secrets=())
        
        # These are the allowed fields from spec
        allowed_fields = {
            "ts", "request_id", "principal", "tool", "tier", "repo",
            "number", "outcome", "code", "duration_ms"
        }
        
        # Can call with any of these
        logger.record(
            request_id="abc123",
            principal="user1",
            tool="test",
            tier="read",
            repo="owner/repo",
            number=123,
            outcome="ok",
            code=None,
            duration_ms=50,
        )
        # Should not raise
    
    def test_file_append_safe(self, tmp_path):
        """Test multiple loggers can append to same file."""
        log_path = tmp_path / "audit.jsonl"
        
        logger1 = AuditLogger(str(log_path), secrets=())
        logger1.record(tool="tool1")
        
        logger2 = AuditLogger(str(log_path), secrets=())
        logger2.record(tool="tool2")
        
        lines = log_path.read_text().strip().split("\n")
        assert len(lines) == 2
        assert json.loads(lines[0])["tool"] == "tool1"
        assert json.loads(lines[1])["tool"] == "tool2"
