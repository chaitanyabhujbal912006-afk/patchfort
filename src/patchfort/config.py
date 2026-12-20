"""Configuration and settings for patchfort.

All configuration is loaded from environment variables with GHTRIAGE_ prefix.
Settings are validated at startup and fail fast on invalid configuration.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Tier(StrEnum):
    """Capability tier levels."""

    READ = "read"
    TRIAGE = "triage"
    WRITE = "write"


_PATTERN_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/(\*|[A-Za-z0-9_.-]{1,100})$")
_LOOPBACK = {"127.0.0.1", "::1", "localhost"}


class Settings(BaseSettings):
    """Server configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="GHTRIAGE_", env_file=".env", extra="ignore", frozen=True
    )

    # GitHub
    github_token: SecretStr
    github_api_url: str = "https://api.github.com"

    # GitHub App Authentication
    github_app_id: int | None = None
    github_app_private_key: SecretStr | None = None
    github_app_installation_id: int | None = None

    # Security
    tiers: str = "read"
    allowed_repos: str
    handle_secret: SecretStr | None = None
    handle_ttl_seconds: int = Field(600, ge=30, le=3600)
    handle_store_path: str | None = None
    handle_store_redis_url: str | None = None

    # Limits
    max_output_chars: int = Field(20_000, ge=1_000, le=200_000)
    max_diff_chars: int = Field(40_000, ge=1_000, le=400_000)
    max_diff_download_bytes: int = Field(2_000_000, ge=10_000, le=20_000_000)
    max_comment_chars: int = Field(2_000, ge=100, le=5_000)

    # Comments
    comment_footer: str = "_Posted by an AI assistant via patchfort._"
    comment_link_hosts: str = "github.com"

    # Rate limiting
    rate_limit_per_min: int = Field(60, ge=1, le=10_000)
    write_rate_limit_per_min: int = Field(10, ge=1, le=1_000)

    # Transport
    transport: Literal["stdio", "http"] = "stdio"
    http_host: str = "127.0.0.1"
    http_port: int = Field(8080, ge=1, le=65535)
    http_bearer_tokens: SecretStr | None = None
    allowed_origins: str = ""

    # OAuth 2.1 Resource Server
    oauth_jwks_url: str | None = None
    oauth_issuer: str | None = None
    oauth_audience: str | None = None
    oauth_jwks_cache_ttl: int = Field(300, ge=60, le=3600)

    # Audit
    audit_log_path: str | None = None

    # Overrides
    allow_broad_token: bool = False
    require_elicitation: bool = False

    # ---- Parsed views ----

    @property
    def tier_set(self) -> frozenset[Tier]:
        """Parse and normalize tier configuration."""
        tiers = {Tier(t.strip()) for t in self.tiers.split(",") if t.strip()}
        tiers.add(Tier.READ)  # READ is always enabled
        return frozenset(tiers)

    @property
    def repo_patterns(self) -> tuple[str, ...]:
        """Parse repository allowlist patterns."""
        return tuple(p.strip().lower() for p in self.allowed_repos.split(",") if p.strip())

    @property
    def bearer_tokens(self) -> tuple[str, ...]:
        """Parse HTTP bearer tokens."""
        raw = self.http_bearer_tokens.get_secret_value() if self.http_bearer_tokens else ""
        return tuple(t.strip() for t in raw.split(",") if t.strip())

    @property
    def link_hosts(self) -> tuple[str, ...]:
        """Parse allowed link hosts for comments."""
        return tuple(h.strip().lower() for h in self.comment_link_hosts.split(",") if h.strip())

    @property
    def origins(self) -> tuple[str, ...]:
        """Parse allowed CORS origins."""
        return tuple(o.strip() for o in self.allowed_origins.split(",") if o.strip())

    # ---- Validation ----

    @model_validator(mode="after")
    def _validate(self) -> Settings:
        """Validate configuration after loading."""
        # Validate tiers
        try:
            tiers = self.tier_set
        except ValueError as exc:
            raise ValueError("GHTRIAGE_TIERS must be a comma list of: read, triage, write") from exc

        # Validate repo patterns
        patterns = self.repo_patterns
        if not patterns:
            raise ValueError("GHTRIAGE_ALLOWED_REPOS must list at least one owner/repo or owner/*")
        for p in patterns:
            if not _PATTERN_RE.fullmatch(p) or any(seg in {".", ".."} for seg in p.split("/")):
                raise ValueError(f"Invalid repo pattern in GHTRIAGE_ALLOWED_REPOS: {p!r}")

        # Validate handle secret for write tiers
        if tiers & {Tier.TRIAGE, Tier.WRITE}:
            secret = self.handle_secret.get_secret_value() if self.handle_secret else ""
            if len(secret.encode()) < 32:
                raise ValueError(
                    "GHTRIAGE_HANDLE_SECRET (>= 32 bytes) is required for triage/write tiers"
                )

        # Validate GitHub API URL
        url = self.github_api_url
        if not (
            url.startswith("https://") or url.startswith(("http://127.0.0.1", "http://localhost"))
        ):
            raise ValueError("GHTRIAGE_GITHUB_API_URL must use https://")

        # Validate GitHub authentication
        has_token = bool(self.github_token.get_secret_value() if self.github_token else "")
        has_app = all(
            [
                self.github_app_id is not None,
                self.github_app_private_key is not None,
                self.github_app_installation_id is not None,
            ]
        )
        if not has_token and not has_app:
            raise ValueError(
                "Either GHTRIAGE_GITHUB_TOKEN or GHTRIAGE_GITHUB_APP_ID + "
                "GHTRIAGE_GITHUB_APP_PRIVATE_KEY + GHTRIAGE_GITHUB_APP_INSTALLATION_ID required"
            )
        if has_app and has_token:
            raise ValueError(
                "Cannot use both GHTRIAGE_GITHUB_TOKEN and GitHub App authentication simultaneously"
            )

        # Validate HTTP transport config
        if self.transport == "http":
            has_static_tokens = bool(self.bearer_tokens)
            has_oauth = bool(self.oauth_jwks_url)
            if not has_static_tokens and not has_oauth:
                raise ValueError(
                    "HTTP transport requires either GHTRIAGE_HTTP_BEARER_TOKENS "
                    "or GHTRIAGE_OAUTH_JWKS_URL"
                )
            if has_static_tokens and any(len(t) < 32 for t in self.bearer_tokens):
                raise ValueError("GHTRIAGE_HTTP_BEARER_TOKENS must be >= 32 chars each")
            if has_oauth and not self.oauth_issuer:
                raise ValueError(
                    "GHTRIAGE_OAUTH_ISSUER is required when using OAuth 2.1 "
                    "(GHTRIAGE_OAUTH_JWKS_URL)"
                )

        return self
