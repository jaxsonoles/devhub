"""devhub must never write to GitHub (or any external service), and its own
API may only write to the local to-do list."""

import ast
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import make_poller
from devhub.github import GitHub, ReadOnlyViolation
from devhub.health import check_all
from devhub.main import create_app

PACKAGE = Path(__file__).resolve().parent.parent / "devhub"


def _ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"ok": True})


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
async def test_github_client_blocks_write_methods_before_sending(method):
    sent = []

    def handler(request):
        sent.append(request)
        return _ok(request)

    gh = GitHub("t", transport=httpx.MockTransport(handler))
    with pytest.raises(ReadOnlyViolation):
        await gh._client.request(method, "/repos/o/r/issues")
    assert sent == []  # nothing reached the transport
    await gh.aclose()


async def test_github_client_allows_get():
    gh = GitHub("t", transport=httpx.MockTransport(_ok))
    assert await gh.get("/repos/o/r") == {"ok": True}
    await gh.aclose()


async def test_health_client_is_read_only_too(monkeypatch):
    # check_all only GETs; prove the hook is installed by sending a POST through it.
    captured = {}
    original = httpx.AsyncClient.__init__

    def spy(self, *args, **kwargs):
        captured["hooks"] = kwargs.get("event_hooks", {})
        original(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", spy)
    await check_all([], transport=httpx.MockTransport(_ok))
    hook = captured["hooks"]["request"][0]
    with pytest.raises(ReadOnlyViolation):
        await hook(httpx.Request("POST", "https://example.com"))


def test_every_outbound_http_client_carries_the_guard():
    """Any httpx client built anywhere in the package must install _forbid_writes."""
    offenders = []
    for path in PACKAGE.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and ast.unparse(node.func) in {"httpx.AsyncClient", "httpx.Client"}:
                hooks = next((k.value for k in node.keywords if k.arg == "event_hooks"), None)
                if hooks is None or "_forbid_writes" not in ast.unparse(hooks):
                    offenders.append(f"{path.name}:{node.lineno}")
            if isinstance(node, ast.Call) and ast.unparse(node.func) in {
                "httpx.post", "httpx.put", "httpx.patch", "httpx.delete", "httpx.request", "httpx.get",
            }:
                offenders.append(f"{path.name}:{node.lineno} (module-level httpx call bypasses the guard)")
    assert offenders == []


def test_api_writes_only_under_todos(tmp_path):
    app = create_app(poller=make_poller(tmp_path), start_polling=False)
    writes = set()
    for route in app.routes:
        methods = getattr(route, "methods", None) or set()
        if methods - {"GET", "HEAD"}:
            writes.add((route.path, frozenset(methods)))
    assert {path for path, _ in writes} == {"/api/todos", "/api/todos/{todo_id}", "/api/todos/reorder"}


def test_todo_writes_make_no_outbound_requests(tmp_path):
    sent = []

    def handler(request):
        sent.append(request)
        return httpx.Response(404, json={})

    poller = make_poller(tmp_path, handler)
    with TestClient(create_app(poller=poller, start_polling=False)) as client:
        h = {"X-Devhub": "1"}
        t = client.post("/api/todos", json={"scope": "web", "title": "Ship it", "link": "#12"}, headers=h).json()
        client.patch(f"/api/todos/{t['id']}", json={"done": True}, headers=h)
        client.post("/api/todos/reorder", json={"scope": "web", "ids": [t["id"]]}, headers=h)
        client.delete(f"/api/todos/{t['id']}", headers=h)
        client.get("/api/todos")
    assert sent == []
