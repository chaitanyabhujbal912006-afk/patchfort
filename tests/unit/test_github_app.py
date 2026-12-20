from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr

from patchfort.config import Settings
from patchfort.errors import Unauthorized
from patchfort.github_app import GitHubAppClient


def _settings() -> Settings:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_key = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    return Settings.model_construct(
        github_token=SecretStr("unused"),
        allowed_repos="owner/repo",
        github_app_id=123,
        github_app_private_key=SecretStr(private_key),
        github_app_installation_id=456,
        github_api_url="https://api.github.com",
    )


@pytest.mark.asyncio
@respx.mock
async def test_installation_token_generation_caching_and_startup_check() -> None:
    client = GitHubAppClient(_settings())
    expires = (datetime.now(UTC) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
    route = respx.post("https://api.github.com/app/installations/456/access_tokens").mock(
        return_value=httpx.Response(201, json={"token": "ghs_test", "expires_at": expires})
    )
    check = respx.get("https://api.github.com/rate_limit").mock(
        return_value=httpx.Response(200, json={})
    )

    token = await client.get_token()
    assert token == "ghs_test"
    assert await client.get_token() == token
    assert route.call_count == 1
    await client.startup_check()
    assert check.call_count == 1
    assert route.calls[0].request.headers["X-GitHub-Api-Version"] == "2026-03-10"
    await client.close()


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("status", [401, 403, 404])
async def test_installation_token_maps_auth_failures(status: int) -> None:
    client = GitHubAppClient(_settings())
    respx.post("https://api.github.com/app/installations/456/access_tokens").mock(
        return_value=httpx.Response(status)
    )

    with pytest.raises(Unauthorized):
        await client.get_token()
    await client.close()
