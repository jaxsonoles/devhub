"""A GitHub REST client that can only read.

Every request passes through `_forbid_writes`, which raises before anything
leaves the process if the method is not GET or HEAD. devhub never writes to
GitHub, even if the token it holds could.

Responses are cached by URL with their ETag. GitHub does not count a 304
against the rate limit, so polling stays cheap while a repo is quiet.
"""

from __future__ import annotations

import re
from typing import Any

import httpx

API = "https://api.github.com"
READ_METHODS = {"GET", "HEAD"}
USER_AGENT = "devhub-dashboard"
_NEXT_LINK = re.compile(r'<([^>]+)>;\s*rel="next"')


class ReadOnlyViolation(RuntimeError):
    pass


class GitHubError(RuntimeError):
    pass


async def _forbid_writes(request: httpx.Request) -> None:
    if request.method not in READ_METHODS:
        raise ReadOnlyViolation(f"blocked {request.method} {request.url}: devhub is read-only toward external services")


class GitHub:
    def __init__(self, token: str, transport: httpx.AsyncBaseTransport | None = None):
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": USER_AGENT,
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.token_configured = bool(token)
        self._client = httpx.AsyncClient(
            base_url=API,
            headers=headers,
            timeout=20,
            transport=transport,
            event_hooks={"request": [_forbid_writes]},
        )
        self._cache: dict[str, tuple[str, Any, httpx.Headers]] = {}
        self.rate_remaining: int | None = None
        self.rate_reset: int | None = None

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get(self, url: str, params: dict[str, Any] | None = None) -> tuple[Any, httpx.Headers]:
        key = str(self._client.build_request("GET", url, params=params).url)
        headers = {}
        cached = self._cache.get(key)
        if cached:
            headers["If-None-Match"] = cached[0]
        resp = await self._client.get(url, params=params, headers=headers)
        if "x-ratelimit-remaining" in resp.headers:
            self.rate_remaining = int(resp.headers["x-ratelimit-remaining"])
            self.rate_reset = int(resp.headers.get("x-ratelimit-reset", 0))
        if resp.status_code == 304 and cached:
            return cached[1], cached[2]
        if resp.status_code >= 400:
            message = resp.json().get("message", "") if resp.headers.get("content-type", "").startswith("application/json") else ""
            raise GitHubError(f"GET {resp.request.url.path} -> {resp.status_code} {message}".strip())
        body = resp.json()
        if etag := resp.headers.get("etag"):
            self._cache[key] = (etag, body, resp.headers)
        return body, resp.headers

    async def get(self, path: str, **params: Any) -> Any:
        body, _ = await self._get(path, params or None)
        return body

    async def get_all(self, path: str, max_pages: int = 10, **params: Any) -> list[Any]:
        """Follow `Link: rel="next"` up to `max_pages` pages of 100."""
        params.setdefault("per_page", 100)
        items: list[Any] = []
        url: str | None = path
        query: dict[str, Any] | None = params
        for _ in range(max_pages):
            body, headers = await self._get(url, query)
            items.extend(body)
            match = _NEXT_LINK.search(headers.get("link", ""))
            if not match:
                break
            url, query = match.group(1), None  # the next link carries its own query
        return items

    async def raw_file(self, repo: str, path: str, ref: str) -> bytes | None:
        """A file's bytes at `ref`, or None if it does not exist there."""
        resp = await self._client.get(
            f"/repos/{repo}/contents/{path}",
            params={"ref": ref},
            headers={"Accept": "application/vnd.github.raw"},
        )
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise GitHubError(f"GET contents/{path} -> {resp.status_code}")
        return resp.content
