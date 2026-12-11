"""Async GitHub REST API client.

Implements all GitHub API operations needed for issue/PR triage:
- Issues (get, search, comments)
- Pull requests (get, files, diff)
- Labels (list, get, add, remove)

Security features:
- Never includes tokens in error messages
- Retries only idempotent operations
- Validates token at startup
- Maps HTTP status codes to typed errors
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import quote

import httpx

from .errors import NotFound, RateLimited, UpstreamError, ValidationFailed

# GitHub API version (verified 2026-12-01)
_API_VERSION = "2022-11-28"

# Username validation pattern
_USER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})(?:\[bot\])?$")


def build_search_query(
    *,
    repo: str,
    kind: str,
    query: str,
    state: str,
    labels: list[str],
    author: str | None,
) -> str:
    """Build GitHub search query with qualifier injection prevention.

    Args:
        repo: Repository (normalized)
        kind: "issue" or "pr"
        query: Free-text query (qualifiers stripped)
        state: "open", "closed", or "all"
        labels: Label names to filter by (max 5)
        author: GitHub username filter

    Returns:
        Safe search query string

    Raises:
        ValidationFailed: If author is not a valid username
    """
    # Strip qualifiers and newlines from free text
    free = re.sub(r"[:\r\n\"]", " ", query)[:256].strip()
    parts = [free] if free else []

    # Add server-controlled qualifiers
    parts += [f"repo:{repo}", "is:issue" if kind == "issue" else "is:pr"]

    if state != "all":
        parts.append(f"state:{state}")

    # Add label filters (sanitized)
    for lab in labels[:5]:
        clean_label = re.sub(r'["\r\n]', "", lab)[:100]
        parts.append(f'label:"{clean_label}"')

    # Add author filter (validated)
    if author:
        if not _USER_RE.fullmatch(author):
            raise ValidationFailed("author is not a valid GitHub username.")
        parts.append(f"author:{author}")

    return " ".join(parts)


class GitHubClient:
    """Async GitHub REST API client."""

    def __init__(
        self,
        token: str | None = None,
        api_url: str = "https://api.github.com",
        version: str = "0.1.0",
        token_provider: Callable[[], str | Awaitable[str]] | None = None,
    ) -> None:
        """Initialize GitHub client.

        Args:
            token: GitHub personal access token (static)
            api_url: GitHub API base URL
            version: Server version for User-Agent
            token_provider: Optional callable that returns a fresh token (for GitHub App)
        """
        self._static_token = token
        self._token_provider = token_provider
        self._api_url = api_url.rstrip("/")
        self._version = version
        self._client = httpx.AsyncClient(
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": _API_VERSION,
                "User-Agent": f"patchfort/{version}",
            },
            timeout=httpx.Timeout(15.0, connect=5.0),
            follow_redirects=False,
        )

    async def _get_auth_header(self) -> dict[str, str]:
        """Get authorization header with current token."""
        if self._token_provider:
            token = self._token_provider()
            if asyncio.iscoroutine(token):
                token = await token
        elif self._static_token:
            token = self._static_token
        else:
            raise RuntimeError("No GitHub token or token provider configured")
        return {"Authorization": f"Bearer {token}"}

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.aclose()

    def _handle_status(self, response: httpx.Response) -> None:
        """Map HTTP status to typed errors.

        Args:
            response: HTTP response

        Raises:
            NotFound: 404 status
            Unauthorized: 401 status
            RateLimited: 403/429 with rate limit info
            UpstreamError: Other 4xx/5xx errors
        """
        status = response.status_code

        if 200 <= status < 300:
            return

        # 404: Not found or not visible
        if status == 404:
            raise NotFound("Not found, or not visible to the configured token.")

        # 401: Bad token
        if status == 401:
            raise UpstreamError("GitHub rejected the configured token.")

        # Rate limiting
        if status in (403, 429):
            # Check rate limit headers
            remaining = response.headers.get("x-ratelimit-remaining")
            retry_after = response.headers.get("retry-after")
            if remaining == "0" or retry_after:
                raise RateLimited("GitHub rate limit exceeded. Wait before retrying.")
            # Other 403 (permissions)
            if status == 403:
                raise UpstreamError("GitHub denied the request: the token lacks permission.")

        # Other errors
        raise UpstreamError(f"GitHub returned {status}.")

    async def _request(
        self, method: str, path: str, **kwargs: Any
    ) -> httpx.Response:
        """Execute HTTP request with auth header."""
        url = f"{self._api_url}{path}"
        auth_header = await self._get_auth_header()
        headers = {**auth_header, **kwargs.pop("headers", {})}

        if method == "GET":
            # Retry logic for GET (idempotent)
            for attempt in range(3):
                try:
                    response = await self._client.get(url, headers=headers, **kwargs)
                    # Retry server errors on idempotent GET
                    if response.status_code in (502, 503, 504) and attempt < 2:
                        await asyncio.sleep(0.5 * (2**attempt))
                        continue
                    self._handle_status(response)
                    return response
                except (httpx.TransportError, httpx.TimeoutException) as exc:
                    if attempt == 2:  # Last attempt
                        raise UpstreamError("Failed to connect to GitHub API.") from exc
                    # Exponential backoff
                    await asyncio.sleep(0.5 * (2**attempt))
                except httpx.HTTPStatusError as exc:
                    # Don't retry on HTTP errors
                    self._handle_status(exc.response)
                    raise

            raise UpstreamError("Failed to connect to GitHub API.")
        else:
            # POST, DELETE, etc. (no retries)
            response = await self._client.request(method, url, headers=headers, **kwargs)
            self._handle_status(response)
            return response

    async def _get(self, path: str, **params: Any) -> Any:
        """Execute GET request with retries."""
        response = await self._request("GET", path, params=params)
        result = response.json()
        if not isinstance(result, (dict, list)):
            raise UpstreamError("Unexpected response from GitHub API.")
        return result

    async def _post(self, path: str, json: dict[str, Any]) -> Any:
        """Execute POST request (no retries)."""
        response = await self._request("POST", path, json=json)
        result = response.json()
        if not isinstance(result, (dict, list)):
            raise UpstreamError("Unexpected response from GitHub API.")
        return result

    async def _delete(self, path: str, **kwargs: Any) -> None:
        """Execute DELETE request (no retries).

        Args:
            path: API path
            kwargs: Additional headers

        Raises:
            NotFound: If 404 and not acceptable
            UpstreamError: On other errors
        """
        url = f"{self._api_url}{path}"
        auth_header = await self._get_auth_header()
        headers = {**auth_header, **kwargs.get("headers", {})} if kwargs else auth_header
        response = await self._client.delete(url, headers=headers)
        # 404 on delete is acceptable (already removed)
        if response.status_code == 404:
            return
        self._handle_status(response)

    async def startup_check(self, allow_broad_token: bool = False) -> None:
        """Verify token and check for overly broad permissions.

        Args:
            allow_broad_token: If False, warn about broad classic token scopes

        Raises:
            Unauthorized: If token is invalid
            UpstreamError: On other errors
        """
        response = await self._request("GET", "/rate_limit")
        self._handle_status(response)

        # Check for classic token broad scopes
        oauth_scopes = response.headers.get("x-oauth-scopes", "")
        if oauth_scopes and not allow_broad_token:
            scopes = {s.strip() for s in oauth_scopes.split(",")}
            broad = {"repo", "admin:org", "admin:repo_hook", "delete_repo", "workflow"}
            if scopes & broad:
                import sys

                print(
                    f"WARNING: GitHub token has broad scopes: {scopes & broad}. "
                    "Fine-grained tokens are recommended. "
                    "Set GHTRIAGE_ALLOW_BROAD_TOKEN=true to suppress.",
                    file=sys.stderr,
                )

    # ---- Issues ----

    @staticmethod
    def _expect_dict(result: Any) -> dict[str, Any]:
        """Ensure an API response payload is a JSON object."""
        if not isinstance(result, dict):
            raise UpstreamError("Unexpected response from GitHub API.")
        return result

    async def get_issue(self, repo: str, number: int) -> dict[str, Any]:
        """Get issue or PR by number."""
        return self._expect_dict(await self._get(f"/repos/{repo}/issues/{number}"))

    async def list_issue_comments(
        self, repo: str, number: int, per_page: int = 30
    ) -> list[dict[str, Any]]:
        """List comments on an issue/PR."""
        result = await self._get(f"/repos/{repo}/issues/{number}/comments", per_page=per_page)
        return result if isinstance(result, list) else []

    async def search_issues(self, query: str, page: int = 1, per_page: int = 30) -> dict[str, Any]:
        """Search issues and PRs."""
        return self._expect_dict(
            await self._get("/search/issues", q=query, page=page, per_page=per_page)
        )

    # ---- Pull Requests ----

    async def get_pull(self, repo: str, number: int) -> dict[str, Any]:
        """Get pull request details."""
        return self._expect_dict(await self._get(f"/repos/{repo}/pulls/{number}"))

    async def list_pr_files(
        self, repo: str, number: int, page: int = 1, per_page: int = 30
    ) -> list[dict[str, Any]]:
        """List files changed in a PR."""
        result = await self._get(
            f"/repos/{repo}/pulls/{number}/files", page=page, per_page=per_page
        )
        return result if isinstance(result, list) else []

    async def stream_pr_diff(self, repo: str, number: int, max_bytes: int) -> tuple[str, bool]:
        """Stream PR diff with size limit.

        Args:
            repo: Repository
            number: PR number
            max_bytes: Maximum bytes to download

        Returns:
            Tuple of (diff_text, was_truncated)
        """
        url = f"{self._api_url}/repos/{repo}/pulls/{number}"
        auth_header = await self._get_auth_header()
        headers = {**auth_header, "Accept": "application/vnd.github.diff"}

        content = bytearray()
        truncated = False

        async with self._client.stream("GET", url, headers=headers) as response:
            self._handle_status(response)
            async for chunk in response.aiter_bytes():
                content.extend(chunk)
                if len(content) > max_bytes:
                    truncated = True
                    break

        return content[:max_bytes].decode("utf-8", errors="replace"), truncated

    # ---- Labels ----

    async def list_labels(self, repo: str, page: int = 1) -> list[dict[str, Any]]:
        """List repository labels."""
        result = await self._get(f"/repos/{repo}/labels", page=page, per_page=100)
        return result if isinstance(result, list) else []

    async def get_issue_labels(self, repo: str, number: int) -> list[dict[str, Any]]:
        """Get labels on an issue/PR."""
        result = await self._get(f"/repos/{repo}/issues/{number}/labels")
        return result if isinstance(result, list) else []

    async def add_labels(self, repo: str, number: int, labels: list[str]) -> list[dict[str, Any]]:
        """Add labels to an issue/PR."""
        result = await self._post(f"/repos/{repo}/issues/{number}/labels", json={"labels": labels})
        return result if isinstance(result, list) else []

    async def remove_label(self, repo: str, number: int, label: str) -> None:
        """Remove a label from an issue/PR."""
        # URL-encode label name
        encoded = quote(label, safe="")
        await self._delete(f"/repos/{repo}/issues/{number}/labels/{encoded}")

    # ---- Comments ----

    async def create_comment(self, repo: str, number: int, body: str) -> dict[str, Any]:
        """Create a comment on an issue/PR."""
        return self._expect_dict(
            await self._post(f"/repos/{repo}/issues/{number}/comments", json={"body": body})
        )
