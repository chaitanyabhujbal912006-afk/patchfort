"""Tests for HMAC-signed handles."""

import asyncio
import time

import pytest

from patchfort.errors import HandleExpired, InvalidHandle
from patchfort.handles import (
    HandleCodec,
    InMemoryConsumedStore,
    SqliteConsumedStore,
    _b64d,
    _b64e,
)


class TestBase64:
    """Tests for base64 encoding/decoding."""
    
    def test_b64e_decode_roundtrip(self):
        """Test base64 encode/decode roundtrip."""
        original = b"test data 123"
        encoded = _b64e(original)
        decoded = _b64d(encoded)
        assert decoded == original
    
    def test_b64e_no_padding(self):
        """Test base64 encoding has no padding."""
        encoded = _b64e(b"test")
        assert "=" not in encoded


class TestHandleCodec:
    """Tests for HandleCodec."""
    
    def test_mint_and_verify(self, mock_clock):
        """Test minting and verifying a handle."""
        codec = HandleCodec(b"a" * 32, 300, mock_clock)
        
        handle, payload = codec.mint(
            kind="labels.v1",
            repo="owner/repo",
            number=123,
            data={"add": ["bug"], "remove": []},
            principal="local",
        )
        
        # Verify
        verified = codec.verify(handle, expected_kind="labels.v1", principal="local")
        
        assert verified.kind == "labels.v1"
        assert verified.repo == "owner/repo"
        assert verified.number == 123
        assert verified.data == {"add": ["bug"], "remove": []}
        assert verified.principal == "local"
        assert verified.jti == payload.jti
    
    def test_verify_wrong_kind(self, mock_clock):
        """Test verification fails with wrong kind."""
        codec = HandleCodec(b"a" * 32, 300, mock_clock)
        
        handle, _ = codec.mint(
            kind="labels.v1",
            repo="owner/repo",
            number=123,
            data={},
            principal="local",
        )
        
        with pytest.raises(InvalidHandle) as exc_info:
            codec.verify(handle, expected_kind="comment.v1", principal="local")
        
        assert "different action" in str(exc_info.value)
    
    def test_verify_wrong_principal(self, mock_clock):
        """Test verification fails with wrong principal."""
        codec = HandleCodec(b"a" * 32, 300, mock_clock)
        
        handle, _ = codec.mint(
            kind="labels.v1",
            repo="owner/repo",
            number=123,
            data={},
            principal="user1",
        )
        
        with pytest.raises(InvalidHandle) as exc_info:
            codec.verify(handle, expected_kind="labels.v1", principal="user2")
        
        assert "not issued to this client" in str(exc_info.value)
    
    def test_verify_expired(self, mock_clock):
        """Test verification fails after expiry."""
        codec = HandleCodec(b"a" * 32, 300, mock_clock)
        
        handle, _ = codec.mint(
            kind="labels.v1",
            repo="owner/repo",
            number=123,
            data={},
            principal="local",
        )
        
        # Advance clock past expiry
        mock_clock.advance(301)
        
        with pytest.raises(HandleExpired):
            codec.verify(handle, expected_kind="labels.v1", principal="local")
    
    def test_verify_tampered_signature(self, mock_clock):
        """Test tampered signature is rejected."""
        codec = HandleCodec(b"a" * 32, 300, mock_clock)
        
        handle, _ = codec.mint(
            kind="labels.v1",
            repo="owner/repo",
            number=123,
            data={},
            principal="local",
        )
        
        # Tamper with signature
        parts = handle.split(".")
        tampered = f"{parts[0]}.{parts[1]}.tampered"
        
        with pytest.raises(InvalidHandle):
            codec.verify(tampered, expected_kind="labels.v1", principal="local")
    
    def test_verify_tampered_body(self, mock_clock):
        """Test tampered body is rejected."""
        codec = HandleCodec(b"a" * 32, 300, mock_clock)
        
        handle, _ = codec.mint(
            kind="labels.v1",
            repo="owner/repo",
            number=123,
            data={},
            principal="local",
        )
        
        # Tamper with body
        parts = handle.split(".")
        tampered = f"{parts[0]}.tampered.{parts[2]}"
        
        with pytest.raises(InvalidHandle):
            codec.verify(tampered, expected_kind="labels.v1", principal="local")
    
    def test_verify_over_length(self, mock_clock):
        """Test over-length tokens are rejected."""
        codec = HandleCodec(b"a" * 32, 300, mock_clock)
        
        long_token = "ghm1." + "A" * 9000 + ".signature"
        
        with pytest.raises(InvalidHandle) as exc_info:
            codec.verify(long_token, expected_kind="labels.v1", principal="local")
        
        assert "Invalid handle" in str(exc_info.value)
    
    def test_verify_garbage_input(self, mock_clock):
        """Test garbage input is rejected."""
        codec = HandleCodec(b"a" * 32, 300, mock_clock)
        
        with pytest.raises(InvalidHandle):
            codec.verify("not a handle", expected_kind="labels.v1", principal="local")
        
        with pytest.raises(InvalidHandle):
            codec.verify("", expected_kind="labels.v1", principal="local")
        
        with pytest.raises(InvalidHandle):
            codec.verify("ghm1.only", expected_kind="labels.v1", principal="local")
    
    def test_verify_non_ascii(self, mock_clock):
        """Test non-ASCII input is rejected."""
        codec = HandleCodec(b"a" * 32, 300, mock_clock)
        
        with pytest.raises(InvalidHandle):
            codec.verify("ghm1.😀.sig", expected_kind="labels.v1", principal="local")
    
    def test_secret_too_short(self):
        """Test secret < 32 bytes is rejected."""
        with pytest.raises(ValueError) as exc_info:
            HandleCodec(b"short", 300)
        
        assert ">= 32 bytes" in str(exc_info.value)
    
    def test_cross_instance_verification(self, mock_clock):
        """Test two codecs with same secret verify each other's handles."""
        codec1 = HandleCodec(b"a" * 32, 300, mock_clock)
        codec2 = HandleCodec(b"a" * 32, 300, mock_clock)
        
        handle, _ = codec1.mint(
            kind="labels.v1",
            repo="owner/repo",
            number=123,
            data={},
            principal="local",
        )
        
        # codec2 should be able to verify
        verified = codec2.verify(handle, expected_kind="labels.v1", principal="local")
        assert verified.repo == "owner/repo"
    
    def test_different_secrets_reject(self, mock_clock):
        """Test different secrets reject each other's handles."""
        codec1 = HandleCodec(b"a" * 32, 300, mock_clock)
        codec2 = HandleCodec(b"b" * 32, 300, mock_clock)
        
        handle, _ = codec1.mint(
            kind="labels.v1",
            repo="owner/repo",
            number=123,
            data={},
            principal="local",
        )
        
        with pytest.raises(InvalidHandle):
            codec2.verify(handle, expected_kind="labels.v1", principal="local")


class TestInMemoryConsumedStore:
    """Tests for InMemoryConsumedStore."""
    
    @pytest.mark.asyncio
    async def test_first_consume_returns_true(self, mock_clock):
        """Test first consume returns True."""
        store = InMemoryConsumedStore(mock_clock)
        result = await store.consume("jti123", 9999999)
        assert result is True
    
    @pytest.mark.asyncio
    async def test_replay_returns_false(self, mock_clock):
        """Test replay returns False."""
        store = InMemoryConsumedStore(mock_clock)
        await store.consume("jti123", 9999999)
        result = await store.consume("jti123", 9999999)
        assert result is False
    
    @pytest.mark.asyncio
    async def test_different_jti_both_true(self, mock_clock):
        """Test different JTIs are both allowed."""
        store = InMemoryConsumedStore(mock_clock)
        result1 = await store.consume("jti1", 9999999)
        result2 = await store.consume("jti2", 9999999)
        assert result1 is True
        assert result2 is True
    
    @pytest.mark.asyncio
    async def test_expired_entries_cleaned(self, mock_clock):
        """Test expired entries are cleaned up."""
        store = InMemoryConsumedStore(mock_clock)
        
        # Consume with soon-to-expire exp
        await store.consume("jti1", 1000001)
        
        # Advance clock past expiry
        mock_clock.advance(2)
        
        # Should be cleaned up, so jti1 can be consumed again
        result = await store.consume("jti1", 9999999)
        assert result is True
    
    @pytest.mark.asyncio
    async def test_concurrent_consume(self, mock_clock):
        """Test concurrent consume of same JTI - exactly one True."""
        store = InMemoryConsumedStore(mock_clock)
        
        async def consume():
            return await store.consume("jti1", 9999999)
        
        # Run 50 concurrent consumes
        results = await asyncio.gather(*[consume() for _ in range(50)])
        
        # Exactly one should be True
        assert sum(results) == 1


class TestSqliteConsumedStore:
    """Tests for SqliteConsumedStore."""
    
    @pytest.mark.asyncio
    async def test_basic_consume(self, tmp_path, mock_clock):
        """Test basic consume in SQLite store."""
        db_path = tmp_path / "test.db"
        store = SqliteConsumedStore(str(db_path), mock_clock)
        
        result = await store.consume("jti123", 9999999)
        assert result is True
        
        # Replay should return False
        result = await store.consume("jti123", 9999999)
        assert result is False
    
    @pytest.mark.asyncio
    async def test_cross_instance(self, tmp_path, mock_clock):
        """Test two stores on same file see each other's consumption."""
        db_path = tmp_path / "test.db"
        
        store1 = SqliteConsumedStore(str(db_path), mock_clock)
        store2 = SqliteConsumedStore(str(db_path), mock_clock)
        
        # Store1 consumes
        result1 = await store1.consume("jti123", 9999999)
        assert result1 is True
        
        # Store2 should see it as replayed
        result2 = await store2.consume("jti123", 9999999)
        assert result2 is False
    
    @pytest.mark.asyncio
    async def test_expired_cleanup(self, tmp_path, mock_clock):
        """Test expired entries are cleaned up."""
        db_path = tmp_path / "test.db"
        store = SqliteConsumedStore(str(db_path), mock_clock)
        
        # Consume with soon-to-expire exp
        await store.consume("jti1", 1000001)
        
        # Advance clock past expiry
        mock_clock.advance(2)
        
        # Should be cleaned up
        result = await store.consume("jti1", 9999999)
        assert result is True
