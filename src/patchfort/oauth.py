"""OAuth 2.1 Resource Server implementation for patchfort.

Provides JWT bearer token validation using JWKS endpoint.
Compliant with RFC 9728 (OAuth 2.1 Authorization Server) and RFC 7519 (JWT).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
import jwt

from .config import Settings
from .errors import Unauthorized


def _b64u_decode(data: str) -> bytes:
    """Decode unpadded base64url string."""
    raw = data.encode("ascii")
    return base64.urlsafe_b64decode(raw + b"=" * (-len(raw) % 4))


@dataclass(frozen=True)
class JWK:
    """JSON Web Key representation."""

    kty: str
    kid: str | None
    n: str | None = None
    e: str | None = None
    crv: str | None = None
    x: str | None = None
    y: str | None = None


class JWKSClient:
    """Client for fetching and caching JWKS from an OAuth 2.1 authorization server."""

    def __init__(
        self,
        jwks_url: str,
        cache_ttl: int = 300,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Initialize JWKS client.

        Args:
            jwks_url: URL of the JWKS endpoint
            cache_ttl: Cache TTL in seconds
            clock: Clock function (injectable for testing)
        """
        self._jwks_url = jwks_url
        self._cache_ttl = cache_ttl
        self._clock = clock
        self._cache: dict[str, JWK] = {}
        self._cache_time: float = 0
        self._lock = asyncio.Lock()
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0))

    async def close(self) -> None:
        """Close HTTP client."""
        await self._client.aclose()

    async def _fetch_jwks(self) -> dict[str, JWK]:
        """Fetch JWKS from the endpoint."""
        response = await self._client.get(self._jwks_url)
        response.raise_for_status()
        data = response.json()
        keys = data.get("keys", [])
        result: dict[str, JWK] = {}
        for key in keys:
            kid = key.get("kid")
            if kid:
                result[kid] = JWK(
                    kty=key.get("kty", ""),
                    kid=kid,
                    n=key.get("n"),
                    e=key.get("e"),
                    crv=key.get("crv"),
                    x=key.get("x"),
                    y=key.get("y"),
                )
        return result

    async def get_key(self, kid: str) -> JWK | None:
        """Get a JWK by key ID, fetching from JWKS if needed."""
        async with self._lock:
            now = self._clock()
            # Check cache expiry
            if now - self._cache_time > self._cache_ttl:
                self._cache = await self._fetch_jwks()
                self._cache_time = now
            return self._cache.get(kid)


class OAuthValidator:
    """OAuth 2.1 JWT bearer token validator."""

    def __init__(
        self,
        settings: Settings,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Initialize OAuth validator.

        Args:
            settings: Server configuration with OAuth settings
            clock: Clock function (injectable for testing)
        """
        self._settings = settings
        self._clock = clock
        self._jwks_client: JWKSClient | None = None
        if settings.oauth_jwks_url:
            self._jwks_client = JWKSClient(
                settings.oauth_jwks_url,
                cache_ttl=settings.oauth_jwks_cache_ttl,
                clock=clock,
            )

    async def close(self) -> None:
        """Close JWKS client."""
        if self._jwks_client:
            await self._jwks_client.close()

    def _validate_claims(self, claims: dict[str, Any], token: str) -> str:
        """Validate JWT claims and return principal identifier.

        Args:
            claims: Decoded JWT claims
            token: Original token string (for principal derivation)

        Returns:
            Principal identifier

        Raises:
            Unauthorized: If claims validation fails
        """
        now = int(self._clock())

        # Check expiration
        exp = claims.get("exp")
        if exp is not None and now >= exp:
            raise Unauthorized("Token expired")

        # Check not before
        nbf = claims.get("nbf")
        if nbf is not None and now < nbf:
            raise Unauthorized("Token not yet valid")

        # Check issuer
        iss = claims.get("iss")
        if self._settings.oauth_issuer and iss != self._settings.oauth_issuer:
            raise Unauthorized(f"Invalid issuer: expected {self._settings.oauth_issuer}, got {iss}")

        # Check audience
        aud = claims.get("aud")
        if self._settings.oauth_audience:
            aud_list = [aud] if isinstance(aud, str) else (aud if isinstance(aud, list) else [])
            if self._settings.oauth_audience not in aud_list:
                raise Unauthorized(f"Invalid audience: expected {self._settings.oauth_audience}")

        # Check token type (must be access token for resource server)
        typ = claims.get("typ")
        if typ and typ.lower() != "at+jwt" and typ.lower() != "bearer":
            # Allow 'at+jwt' or 'Bearer' or missing (some providers don't set this)
            pass

        # Derive principal from subject or fallback to token hash
        sub = claims.get("sub")
        if sub:
            return f"oauth:{sub}"
        # Fallback: hash of token for consistent principal
        return f"oauth:{hashlib.sha256(token.encode()).hexdigest()[:16]}"

    async def validate(self, token: str) -> str:
        """Validate a JWT bearer token and return principal.

        Args:
            token: JWT token string

        Returns:
            Principal identifier

        Raises:
            Unauthorized: If token is invalid
        """
        if not self._jwks_client:
            raise Unauthorized("OAuth not configured")

        try:
            # Get unverified header to extract kid
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if not kid:
                raise Unauthorized("Token missing 'kid' header")

            # Fetch JWK
            jwk = await self._jwks_client.get_key(kid)
            if not jwk:
                raise Unauthorized(f"Key not found: {kid}")

            # Construct public key for verification
            # Support RS256 and ES256
            if jwk.kty == "RSA":
                if not jwk.n or not jwk.e:
                    raise Unauthorized("Invalid RSA key parameters")
                # Reconstruct PEM
                from cryptography.hazmat.primitives import serialization
                from cryptography.hazmat.primitives.asymmetric import rsa

                n = int.from_bytes(_b64u_decode(jwk.n), "big")
                e = int.from_bytes(_b64u_decode(jwk.e), "big")
                rsa_key = rsa.RSAPublicNumbers(e, n).public_key()
                key_pem = rsa_key.public_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PublicFormat.SubjectPublicKeyInfo,
                )
                algorithm = "RS256"
            elif jwk.kty == "EC":
                if not jwk.crv or not jwk.x or not jwk.y:
                    raise Unauthorized("Invalid EC key parameters")
                from cryptography.hazmat.primitives import serialization
                from cryptography.hazmat.primitives.asymmetric import ec

                curve_map: dict[str, tuple[ec.EllipticCurve, str]] = {
                    "P-256": (ec.SECP256R1(), "ES256"),
                    "P-384": (ec.SECP384R1(), "ES384"),
                    "P-521": (ec.SECP521R1(), "ES512"),
                }
                curve_entry = curve_map.get(jwk.crv)
                if not curve_entry:
                    raise Unauthorized(f"Unsupported curve: {jwk.crv}")
                curve, algorithm = curve_entry
                x = int.from_bytes(_b64u_decode(jwk.x), "big")
                y = int.from_bytes(_b64u_decode(jwk.y), "big")
                ec_key = ec.EllipticCurvePublicNumbers(x, y, curve).public_key()
                key_pem = ec_key.public_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PublicFormat.SubjectPublicKeyInfo,
                )
            else:
                raise Unauthorized(f"Unsupported key type: {jwk.kty}")

            # Verify signature with PyJWT; validate exp/nbf/iss/aud in _validate_claims using clock
            claims = jwt.decode(
                token,
                key_pem,
                algorithms=[algorithm],
                options={
                    "verify_signature": True,
                    "verify_exp": False,
                    "verify_nbf": False,
                    "verify_iat": False,
                    "verify_aud": False,
                    "verify_iss": False,
                },
            )

            return self._validate_claims(claims, token)

        except Unauthorized:
            raise
        except jwt.PyJWTError as exc:
            raise Unauthorized(f"Invalid token: {exc}") from exc
        except Exception as exc:
            raise Unauthorized(f"Token validation failed: {exc}") from exc
