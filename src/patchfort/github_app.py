"""GitHub App authentication for patchfort.

Generates installation access tokens using a GitHub App's private key.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx
import jwt

from .config import Settings
from .errors import Unauthorized

_API_VERSION = "2026-03-10"


@dataclass(frozen=True)
class InstallationToken:
    """GitHub App installation access token."""

    token: str
    expires_at: int  # Unix timestamp
    repositories: list[dict[str, Any]] | None = None


class GitHubAppClient:
    """Client for GitHub App authentication."""

    def __init__(self, settings: Settings) -> None:
        """Initialize GitHub App client.

        Args:
            settings: Server configuration with GitHub App settings
        """
        self._settings = settings
        self._app_id = settings.github_app_id
        pk = settings.github_app_private_key
        self._private_key = pk.get_secret_value() if pk else ""
        self._installation_id = settings.github_app_installation_id
        self._api_url = settings.github_api_url.rstrip("/")
        self._cached_token: InstallationToken | None = None
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0))

    async def close(self) -> None:
        """Close HTTP client."""
        await self._client.aclose()

    def _generate_jwt(self) -> str:
        """Generate a JWT for GitHub App authentication.

        Returns:
            Signed JWT string
        """
        now = int(time.time())
        payload = {
            "iat": now - 60,  # Allow 60s clock skew
            "exp": now + 600,  # 10 minutes (GitHub max)
            "iss": str(self._app_id),
        }
        return jwt.encode(payload, self._private_key, algorithm="RS256")

    async def _get_installation_token(self) -> InstallationToken:
        """Fetch a new installation access token from GitHub.

        Returns:
            InstallationToken with access token and expiry

        Raises:
            Unauthorized: If authentication fails
        """
        jwt_token = self._generate_jwt()

        response = await self._client.post(
            f"{self._api_url}/app/installations/{self._installation_id}/access_tokens",
            headers={
                "Authorization": f"Bearer {jwt_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": _API_VERSION,
            },
        )

        if response.status_code == 401:
            raise Unauthorized("GitHub App authentication failed: invalid credentials")
        if response.status_code == 403:
            raise Unauthorized("GitHub App authentication failed: insufficient permissions")
        if response.status_code == 404:
            raise Unauthorized("GitHub App installation not found")
        response.raise_for_status()

        data = response.json()
        token = data.get("token")
        expires_at_str = data.get("expires_at")
        repositories = data.get("repositories")

        if not token or not expires_at_str:
            raise Unauthorized("Invalid response from GitHub: missing token or expiry")

        # Parse expiry timestamp
        from datetime import datetime

        expires_at = int(datetime.fromisoformat(expires_at_str.replace("Z", "+00:00")).timestamp())

        return InstallationToken(token=token, expires_at=expires_at, repositories=repositories)

    async def get_token(self) -> str:
        """Get a valid installation access token, refreshing if needed.

        Returns:
            Valid installation access token

        Raises:
            Unauthorized: If authentication fails
        """
        now = int(time.time())

        # Return cached token if still valid (with 60s buffer)
        if self._cached_token and self._cached_token.expires_at > now + 60:
            return self._cached_token.token

        # Fetch new token
        self._cached_token = await self._get_installation_token()
        return self._cached_token.token

    async def startup_check(self) -> None:
        """Verify GitHub App credentials and installation access.

        Raises:
            Unauthorized: If credentials are invalid
        """
        # Test by getting a token and checking rate limit
        token = await self.get_token()

        response = await self._client.get(
            f"{self._api_url}/rate_limit",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": _API_VERSION,
            },
        )

        if response.status_code == 401:
            raise Unauthorized("GitHub App token rejected")
        response.raise_for_status()

        # Check for classic token broad scopes (not applicable for App tokens)
        # App tokens have granular permissions set at installation time

    @property
    def installation_id(self) -> int | None:
        """Get the installation ID."""
        return self._installation_id
