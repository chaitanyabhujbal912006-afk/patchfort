"""Offline unit tests for OAuth 2.1 JWKS fetching and JWT validation."""

from __future__ import annotations

import base64

import httpx
import jwt
import pytest
import respx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from patchfort.config import Settings
from patchfort.errors import Unauthorized
from patchfort.oauth import JWKSClient, OAuthValidator

JWKS_URL = "https://auth.example.com/.well-known/jwks.json"
ISSUER = "https://auth.example.com"
AUDIENCE = "patchfort-api"


def _b64u_int(value: int) -> str:
    length = (value.bit_length() + 7) // 8 or 1
    raw = value.to_bytes(length, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_coord(value: int, size: int = 32) -> str:
    return base64.urlsafe_b64encode(value.to_bytes(size, "big")).rstrip(b"=").decode("ascii")


def _oauth_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "github_token": "ghp_test1234567890123456789012345678901234",
        "allowed_repos": "test/repo1",
        "tiers": "read",
        "transport": "http",
        "oauth_jwks_url": JWKS_URL,
        "oauth_issuer": ISSUER,
        "oauth_audience": AUDIENCE,
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _rsa_keypair() -> tuple[bytes, dict[str, str]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub = private_key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "kid": "rsa-1",
        "n": _b64u_int(pub.n),
        "e": _b64u_int(pub.e),
    }
    return pem, jwk


def _ec_keypair() -> tuple[bytes, dict[str, str]]:
    private_key = ec.generate_private_key(ec.SECP256R1())
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub = private_key.public_key().public_numbers()
    jwk = {
        "kty": "EC",
        "kid": "ec-1",
        "crv": "P-256",
        "x": _b64u_coord(pub.x),
        "y": _b64u_coord(pub.y),
    }
    return pem, jwk


class TestJWKSClient:
    @respx.mock
    async def test_fetches_and_caches_keys(self) -> None:
        _, rsa_jwk = _rsa_keypair()
        now = [1000.0]
        route = respx.get(JWKS_URL).mock(
            return_value=httpx.Response(200, json={"keys": [rsa_jwk]})
        )
        client = JWKSClient(JWKS_URL, cache_ttl=300, clock=lambda: now[0])
        try:
            first = await client.get_key("rsa-1")
            assert first is not None and first.kid == "rsa-1"
            second = await client.get_key("rsa-1")
            assert second == first
            assert route.call_count == 1

            now[0] = 1400.0
            await client.get_key("rsa-1")
            assert route.call_count == 2
        finally:
            await client.close()


class TestOAuthValidator:
    @respx.mock
    async def test_validates_rs256_and_es256_tokens(self) -> None:
        rsa_pem, rsa_jwk = _rsa_keypair()
        ec_pem, ec_jwk = _ec_keypair()
        respx.get(JWKS_URL).mock(
            return_value=httpx.Response(200, json={"keys": [rsa_jwk, ec_jwk]})
        )

        validator = OAuthValidator(_oauth_settings(), clock=lambda: 1000.0)
        try:
            rsa_tok = jwt.encode(
                {"iss": ISSUER, "aud": AUDIENCE, "sub": "alice", "exp": 1300, "nbf": 900},
                rsa_pem,
                algorithm="RS256",
                headers={"kid": "rsa-1"},
            )
            assert await validator.validate(rsa_tok) == "oauth:alice"

            ec_tok = jwt.encode(
                {"iss": ISSUER, "aud": [AUDIENCE], "exp": 1300},
                ec_pem,
                algorithm="ES256",
                headers={"kid": "ec-1"},
            )
            principal = await validator.validate(ec_tok)
            assert principal.startswith("oauth:") and len(principal) == len("oauth:") + 16
        finally:
            await validator.close()

    @respx.mock
    async def test_rejects_invalid_claims_and_keys(self) -> None:
        rsa_pem, rsa_jwk = _rsa_keypair()
        other_pem, _ = _rsa_keypair()
        respx.get(JWKS_URL).mock(return_value=httpx.Response(200, json={"keys": [rsa_jwk]}))

        validator = OAuthValidator(_oauth_settings(), clock=lambda: 1000.0)
        try:
            # Missing kid
            no_kid = jwt.encode({"iss": ISSUER, "aud": AUDIENCE, "exp": 1300}, rsa_pem, "RS256")
            with pytest.raises(Unauthorized, match="kid"):
                await validator.validate(no_kid)

            # Unknown kid
            bad_kid = jwt.encode(
                {"iss": ISSUER, "aud": AUDIENCE, "exp": 1300},
                rsa_pem,
                "RS256",
                headers={"kid": "missing"},
            )
            with pytest.raises(Unauthorized, match="Key not found"):
                await validator.validate(bad_kid)

            # Bad signature
            bad_sig = jwt.encode(
                {"iss": ISSUER, "aud": AUDIENCE, "exp": 1300},
                other_pem,
                "RS256",
                headers={"kid": "rsa-1"},
            )
            with pytest.raises(Unauthorized, match="Invalid token"):
                await validator.validate(bad_sig)

            # Expired
            expired = jwt.encode(
                {"iss": ISSUER, "aud": AUDIENCE, "exp": 999},
                rsa_pem,
                "RS256",
                headers={"kid": "rsa-1"},
            )
            with pytest.raises(Unauthorized, match="expired"):
                await validator.validate(expired)

            # Not yet valid
            early = jwt.encode(
                {"iss": ISSUER, "aud": AUDIENCE, "exp": 1300, "nbf": 1100},
                rsa_pem,
                "RS256",
                headers={"kid": "rsa-1"},
            )
            with pytest.raises(Unauthorized, match="not yet valid"):
                await validator.validate(early)

            # Wrong issuer
            bad_iss = jwt.encode(
                {"iss": "https://evil.example", "aud": AUDIENCE, "exp": 1300},
                rsa_pem,
                "RS256",
                headers={"kid": "rsa-1"},
            )
            with pytest.raises(Unauthorized, match="Invalid issuer"):
                await validator.validate(bad_iss)

            # Wrong or missing audience
            bad_aud = jwt.encode(
                {"iss": ISSUER, "aud": "other", "exp": 1300},
                rsa_pem,
                "RS256",
                headers={"kid": "rsa-1"},
            )
            with pytest.raises(Unauthorized, match="Invalid audience"):
                await validator.validate(bad_aud)

            no_aud = jwt.encode(
                {"iss": ISSUER, "exp": 1300},
                rsa_pem,
                "RS256",
                headers={"kid": "rsa-1"},
            )
            with pytest.raises(Unauthorized, match="Invalid audience"):
                await validator.validate(no_aud)
        finally:
            await validator.close()
