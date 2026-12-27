"""Uptime, response time and TLS-expiry checks for the URLs in hub.yaml.

The checks send no credentials, and the client carries the same GET/HEAD-only
guard as the GitHub client.
"""

from __future__ import annotations

import asyncio
import socket
import ssl
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import httpx

from .config import HealthTarget
from .github import USER_AGENT, _forbid_writes


def _cert_expiry(host: str, port: int) -> datetime:
    ctx = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=10) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            cert = tls.getpeercert()
    return datetime.fromtimestamp(ssl.cert_time_to_seconds(cert["notAfter"]), UTC)


async def check(target: HealthTarget, client: httpx.AsyncClient, tls: bool = True) -> dict[str, Any]:
    result: dict[str, Any] = {
        "name": target.name, "url": target.url, "expect": target.expect,
        "checked_at": datetime.now(UTC).isoformat(), "status_code": None, "latency_ms": None,
        "server": None, "up": False, "error": None, "cert_expires": None, "cert_days_left": None,
    }
    start = time.perf_counter()
    try:
        resp = await client.get(target.url)
        result["latency_ms"] = round((time.perf_counter() - start) * 1000)
        result["status_code"] = resp.status_code
        result["server"] = resp.headers.get("server")
        result["up"] = resp.status_code < 400 if target.expect == "ok" else resp.status_code < 500
    except httpx.HTTPError as exc:
        result["error"] = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
    parsed = urlparse(target.url)
    if tls and parsed.scheme == "https" and parsed.hostname:
        try:
            expires = await asyncio.to_thread(_cert_expiry, parsed.hostname, parsed.port or 443)
            result["cert_expires"] = expires.isoformat()
            result["cert_days_left"] = (expires - datetime.now(UTC)).days
        except (OSError, ssl.SSLError) as exc:
            result["error"] = result["error"] or f"TLS: {exc}"
    return result


async def check_all(targets: list[HealthTarget] | tuple[HealthTarget, ...],
                    transport: httpx.AsyncBaseTransport | None = None, tls: bool = True) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, transport=transport,
                                 headers={"User-Agent": USER_AGENT},
                                 event_hooks={"request": [_forbid_writes]}) as client:
        return list(await asyncio.gather(*(check(t, client, tls) for t in targets)))
