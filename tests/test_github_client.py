import httpx
import pytest
from pydantic import SecretStr

from due_diligence.github_client import (
    GitHubClient,
    GitHubError,
    GitHubRateLimitError,
    GitHubRequestBudgetExceeded,
)


@pytest.mark.asyncio
async def test_client_caches_and_uses_etag(settings) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if request.headers.get("If-None-Match"):
            return httpx.Response(304)
        return httpx.Response(200, headers={"ETag": '"v1"'}, json={"id": 1})

    client = GitHubClient(settings, transport=httpx.MockTransport(handler))
    try:
        assert await client.get_json("repos/a/b") == {"id": 1}
        assert await client.get_json("repos/a/b") == {"id": 1}
        assert calls == 1
        assert await client.get_json("repos/a/b", refresh=True) == {"id": 1}
        assert calls == 2
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_cache_persists_across_clients(settings) -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"persisted": True})

    first = GitHubClient(settings, transport=httpx.MockTransport(handler))
    await first.get_json("repos/a/b")
    await first.aclose()
    assert list(settings.github_cache_dir.glob("*.json"))
    second = GitHubClient(settings, transport=httpx.MockTransport(handler))
    try:
        assert await second.get_json("repos/a/b") == {"persisted": True}
        assert calls == 1
    finally:
        await second.aclose()


@pytest.mark.asyncio
async def test_primary_rate_limit_has_clear_retry_time(settings) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "9999999999"},
            json={"message": "API rate limit exceeded"},
        )

    client = GitHubClient(settings, transport=httpx.MockTransport(handler))
    try:
        with pytest.raises(GitHubRateLimitError, match="primary rate limit") as caught:
            await client.get_json("rate_limit")
        assert caught.value.retry_after is not None
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_request_budget_is_enforced(settings) -> None:
    settings.github_max_requests = 1

    client = GitHubClient(
        settings,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"ok": True})),
    )
    try:
        await client.get_json("one")
        with pytest.raises(GitHubRequestBudgetExceeded):
            await client.get_json("two")
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_empty_token_does_not_send_authorization(settings) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    settings.github_token = SecretStr("")
    client = GitHubClient(settings, transport=httpx.MockTransport(handler))
    try:
        await client.get_json("test")
        assert "Authorization" not in seen[0].headers
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_file_download_limit_is_enforced(settings) -> None:
    settings.github_max_file_downloads = 1
    client = GitHubClient(
        settings,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200, json={"size": 1, "encoding": "base64", "content": "YQ=="}
            )
        ),
    )
    try:
        await client.contents("o", "r", "one")
        with pytest.raises(GitHubError, match="download limit"):
            await client.contents("o", "r", "two")
    finally:
        await client.aclose()
