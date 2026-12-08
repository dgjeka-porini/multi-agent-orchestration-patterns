import asyncio
import base64
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx

from due_diligence.config import Settings
from due_diligence.tracing import traced


class GitHubError(RuntimeError):
    """A GitHub API request failed."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class GitHubRateLimitError(GitHubError):
    def __init__(
        self,
        message: str,
        *,
        retry_after: float | None,
        status_code: int,
        secondary: bool = False,
    ) -> None:
        super().__init__(message, status_code=status_code)
        self.retry_after = retry_after
        self.secondary = secondary


class GitHubRequestBudgetExceeded(GitHubError):
    pass


class GitHubCacheEntry:
    def __init__(self, data: Any, etag: str | None, expires_at: float) -> None:
        self.data = data
        self.etag = etag
        self.expires_at = expires_at


class GitHubClient:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        token = settings.github_token
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "due-diligence/0.1",
        }
        if token and token.get_secret_value():
            headers["Authorization"] = "Bearer " + token.get_secret_value()
        self._client = httpx.AsyncClient(
            base_url=settings.github_api_url.rstrip("/") + "/",
            headers=headers,
            timeout=settings.github_timeout_seconds,
            transport=transport,
            follow_redirects=False,
        )
        self._semaphore = asyncio.Semaphore(settings.github_max_concurrent_requests)
        self._cache: dict[str, GitHubCacheEntry] = {}
        self._cache_ttl = settings.github_cache_ttl_seconds
        self._cache_dir = Path(settings.github_cache_dir)
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._request_limit = settings.github_max_requests
        self._max_bytes = settings.github_max_response_bytes
        self._max_file_downloads = settings.github_max_file_downloads
        self._max_file_bytes = settings.github_max_file_bytes
        self._downloaded_paths: set[str] = set()
        self._requests = 0
        self._sleep = sleep

    async def aclose(self) -> None:
        await self._client.aclose()

    @property
    def request_count(self) -> int:
        return self._requests

    @property
    def max_file_bytes(self) -> int:
        return self._max_file_bytes

    @property
    def max_file_downloads(self) -> int:
        return self._max_file_downloads

    @traced("github.get")
    async def get_json(
        self,
        path: str,
        *,
        params: dict[str, str | int] | None = None,
        refresh: bool = False,
        retries: int = 0,
    ) -> Any:
        request = self._client.build_request("GET", path.lstrip("/"), params=params)
        key = str(request.url)
        cached = self._cache.get(key) or self._read_cache(key)
        if cached:
            self._cache[key] = cached
        now = time.time()
        if cached and not refresh and cached.expires_at > now:
            return cached.data

        last_error: GitHubRateLimitError | None = None
        for attempt in range(retries + 1):
            if self._requests >= self._request_limit:
                raise GitHubRequestBudgetExceeded(
                    f"GitHub request budget exhausted ({self._request_limit})"
                )
            headers: dict[str, str] = {}
            if cached and cached.etag:
                headers["If-None-Match"] = cached.etag
            async with self._semaphore:
                self._requests += 1
                response = await self._client.get(path.lstrip("/"), params=params, headers=headers)
            if response.status_code == 304 and cached:
                cached.expires_at = time.time() + self._cache_ttl
                self._write_cache(key, cached)
                return cached.data
            if len(response.content) > self._max_bytes:
                raise GitHubError(
                    f"GitHub response exceeded configured {self._max_bytes} byte limit"
                )
            if response.status_code in (403, 429) and self._is_rate_limit(response):
                last_error = self._rate_limit_error(response)
                if attempt < retries and last_error.retry_after is not None:
                    await self._sleep(max(0.0, min(last_error.retry_after, 3600.0)))
                    continue
                raise last_error
            try:
                response.raise_for_status()
                data = response.json()
            except httpx.HTTPStatusError as exc:
                message = self._error_message(response)
                raise GitHubError(
                    f"GitHub {response.status_code}: {message}", status_code=response.status_code
                ) from exc
            except ValueError as exc:
                raise GitHubError("GitHub returned a non-JSON response") from exc
            self._cache[key] = GitHubCacheEntry(
                data, response.headers.get("ETag"), time.time() + self._cache_ttl
            )
            self._write_cache(key, self._cache[key])
            return data
        assert last_error is not None
        raise last_error

    async def repository(self, owner: str, repo: str) -> dict[str, Any]:
        return await self.get_json(f"repos/{owner}/{repo}")

    async def tree(self, owner: str, repo: str, branch: str = "HEAD") -> dict[str, Any]:
        return await self.get_json(
            f"repos/{owner}/{repo}/git/trees/{branch}", params={"recursive": 1}
        )

    async def contents(self, owner: str, repo: str, path: str) -> dict[str, Any]:
        identifier = f"{owner}/{repo}/{path}"
        if identifier not in self._downloaded_paths:
            if len(self._downloaded_paths) >= self._max_file_downloads:
                raise GitHubError(
                    f"GitHub file download limit exhausted ({self._max_file_downloads})"
                )
            self._downloaded_paths.add(identifier)
        data = await self.get_json(f"repos/{owner}/{repo}/contents/{path}")
        return self._validate_file(data, path)

    def _validate_file(self, data: Any, path: str) -> dict[str, Any]:
        if not isinstance(data, dict):
            raise GitHubError(f"Expected file metadata for {path}")
        declared_size = int(data.get("size") or 0)
        content = data.get("content")
        try:
            decoded_size = (
                len(base64.b64decode(content))
                if data.get("encoding") == "base64" and isinstance(content, str)
                else 0
            )
        except ValueError as exc:
            raise GitHubError(f"GitHub file {path} contained invalid base64") from exc
        if max(declared_size, decoded_size) > self._max_file_bytes:
            raise GitHubError(
                f"GitHub file {path} exceeded configured {self._max_file_bytes} byte limit"
            )
        return data

    async def languages(self, owner: str, repo: str) -> dict[str, int]:
        data = await self.get_json(f"repos/{owner}/{repo}/languages")
        return data if isinstance(data, dict) else {}

    async def readme(self, owner: str, repo: str) -> dict[str, Any]:
        identifier = f"{owner}/{repo}/README"
        if identifier not in self._downloaded_paths:
            if len(self._downloaded_paths) >= self._max_file_downloads:
                raise GitHubError(
                    f"GitHub file download limit exhausted ({self._max_file_downloads})"
                )
            self._downloaded_paths.add(identifier)
        data = await self.get_json(f"repos/{owner}/{repo}/readme")
        return self._validate_file(data, "README")

    async def list_json(
        self,
        owner: str,
        repo: str,
        resource: str,
        *,
        per_page: int = 100,
        params: dict[str, str | int] | None = None,
    ) -> list[dict[str, Any]]:
        page = 1
        values: list[dict[str, Any]] = []
        while True:
            data = await self.get_json(
                f"repos/{owner}/{repo}/{resource}",
                params={
                    **(params or {}),
                    "per_page": min(per_page, 100),
                    "page": page,
                },
            )
            if not isinstance(data, list):
                raise GitHubError(f"Expected a list from GitHub {resource} endpoint")
            values.extend(data)
            if len(data) < min(per_page, 100):
                return values
            page += 1

    def _cache_path(self, key: str) -> Path:
        return self._cache_dir / f"{hashlib.sha256(key.encode()).hexdigest()}.json"

    def _read_cache(self, key: str) -> GitHubCacheEntry | None:
        try:
            payload = json.loads(self._cache_path(key).read_text(encoding="utf-8"))
            entry = GitHubCacheEntry(
                payload["data"], payload.get("etag"), float(payload["expires"])
            )
        except (OSError, ValueError, KeyError, TypeError):
            return None
        # Preserve stale entries so their ETag can avoid another payload transfer.
        return entry

    def _write_cache(self, key: str, entry: GitHubCacheEntry) -> None:
        payload = {"expires": entry.expires_at, "etag": entry.etag, "data": entry.data}
        path = self._cache_path(key)
        try:
            path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
            path.chmod(0o600)
        except OSError:
            # A cache is an optimization; inability to persist it must not fail analysis.
            return

    @staticmethod
    def _error_message(response: httpx.Response) -> str:
        try:
            return str(response.json().get("message", response.text[:500]))
        except ValueError:
            return response.text[:500]

    def _rate_limit_error(self, response: httpx.Response) -> GitHubRateLimitError:
        remaining = response.headers.get("X-RateLimit-Remaining")
        reset = response.headers.get("X-RateLimit-Reset")
        retry_after = response.headers.get("Retry-After")
        error_message = self._error_message(response).casefold()
        secondary = "secondary rate limit" in error_message or (
            retry_after is not None and remaining != "0"
        )
        wait: float | None = None
        if retry_after is not None:
            try:
                wait = float(retry_after)
            except ValueError:
                pass
        elif remaining == "0" and reset is not None:
            try:
                wait = max(0.0, float(reset) - time.time())
            except ValueError:
                pass
        elif secondary:
            wait = 60.0
        kind = "secondary" if secondary else "primary"
        wait_text = f"; retry after {int(wait)} seconds" if wait is not None else ""
        return GitHubRateLimitError(
            f"GitHub {kind} rate limit exceeded{wait_text}: {error_message}",
            retry_after=wait,
            status_code=response.status_code,
            secondary=secondary,
        )

    def _is_rate_limit(self, response: httpx.Response) -> bool:
        if response.status_code == 429:
            return True
        if response.headers.get("X-RateLimit-Remaining") == "0":
            return True
        return "rate limit" in self._error_message(response).casefold()
