import pytest
from fastapi.testclient import TestClient

from conftest import make_poller
from devhub.main import create_app, is_own_host
from devhub.poller import health_key, repo_key
from fixtures import issue, payload, pr
from test_poller import fake_github

W = {"X-Devhub": "1"}


def client_for(tmp_path, handler=None):
    return TestClient(create_app(poller=make_poller(tmp_path, handler or fake_github()), start_polling=False))


def test_hub_lists_apps_without_anything_secret(tmp_path):
    with client_for(tmp_path) as c:
        body = c.get("/api/hub").json()
        assert [a["id"] for a in body["apps"]] == ["web", "cli"]
        assert body["apps"][0]["repos"] == ["o/web", "o/shared"]
        assert body["meta"]["token_configured"] is True
        assert "t" not in {str(v) for v in body["meta"].values()}  # the token itself never appears


def test_overview_before_first_poll_is_empty_not_an_error(tmp_path):
    with client_for(tmp_path) as c:
        apps = c.get("/api/overview").json()["apps"]
        assert [a["id"] for a in apps] == ["web", "cli"]
        assert apps[0]["synced_repos"] == 0 and apps[0]["open_issues"] == 0
        assert apps[0]["sync"]["repos"][0] == {"repo": "o/web", "fetched_at": None, "error": None, "error_at": None}


def test_overview_and_detail_after_a_poll(tmp_path):
    with client_for(tmp_path) as c:
        store = c.app.state.poller.store
        store.put(repo_key("o/web"), payload("o/web", open_issues=[issue(1, ["needs-you"])], open_prs=[pr(5, author="renovate[bot]")]))
        store.put(health_key("web"), [{"name": "Site", "up": True, "cert_days_left": 50}])
        web = c.get("/api/overview").json()["apps"][0]
        assert (web["open_issues"], web["needs_you"], web["agent_open_prs"], web["health"]["up"]) == (1, 1, 1, 1)
        d = c.get("/api/apps/web").json()
        assert d["needs_you"][0]["number"] == 1 and d["agents"]["open_prs"][0]["number"] == 5
        assert d["sync"]["health"]["error"] is None
        assert c.get("/api/apps/nope").status_code == 404


def test_refresh_polls_only_that_apps_repos(tmp_path):
    calls = []
    with client_for(tmp_path, fake_github(calls)) as c:
        assert c.get("/api/apps/cli", params={"refresh": 1}).json()["summary"]["synced_repos"] == 2
        polled = {p.split("/")[3] for p in calls if p.count("/") == 3}
        assert polled == {"cli", "shared"}


def test_docs_endpoint_serves_only_configured_docs(tmp_path):
    with client_for(tmp_path) as c:
        c.get("/api/overview", params={"refresh": 1})
        docs = c.get("/api/apps/web/docs").json()
        assert docs["loaded"] is True and [d["path"] for d in docs["docs"]][:2] == ["README.md", "docs/a.md"]
        ok = c.get("/api/apps/web/doc", params={"repo": "o/web", "path": "README.md"}).json()
        assert ok["text"] == "# README.md" and ok["url"].startswith("https://github.com/o/web/blob/")
        assert c.get("/api/apps/web/doc", params={"repo": "o/web", "path": "docs/b.txt"}).status_code == 404
        assert c.get("/api/apps/web/doc", params={"repo": "o/web", "path": "../secrets"}).status_code == 404
        assert c.get("/api/apps/web/doc", params={"repo": "o/web", "path": "docs/huge.md"}).status_code == 413


def test_large_responses_are_gzipped(tmp_path):
    with client_for(tmp_path) as c:
        c.app.state.poller.store.put(repo_key("o/web"), payload("o/web", open_issues=[issue(i, body="x" * 500) for i in range(50)]))
        resp = c.get("/api/apps/web", headers={"Accept-Encoding": "gzip"})
        assert resp.headers.get("content-encoding") == "gzip"


# --- to-dos --------------------------------------------------------------------


def test_todo_crud_over_the_api(tmp_path):
    with client_for(tmp_path) as c:
        a = c.post("/api/todos", json={"title": "Global thing"}, headers=W)
        assert a.status_code == 201 and a.json()["scope"] == "global"
        b = c.post("/api/todos", json={"scope": "web", "title": "Review #1", "link": "#1"}, headers=W).json()
        assert b["link"]["repo"] == "o/web" and b["link"]["number"] == 1
        c2 = c.post("/api/todos", json={"scope": "web", "title": "Second"}, headers=W).json()

        assert [t["id"] for t in c.get("/api/todos", params={"scope": "web"}).json()["todos"]] == [b["id"], c2["id"]]
        order = c.post("/api/todos/reorder", json={"scope": "web", "ids": [c2["id"], b["id"]]}, headers=W).json()
        assert [t["id"] for t in order["todos"]] == [c2["id"], b["id"]]

        done = c.patch(f"/api/todos/{b['id']}", json={"done": True, "title": "Reviewed #1"}, headers=W).json()
        assert done["done"] is True and done["title"] == "Reviewed #1"
        assert c.patch(f"/api/todos/{b['id']}", json={"link": ""}, headers=W).json()["link"] is None

        assert c.delete(f"/api/todos/{a.json()['id']}", headers=W).status_code == 204
        assert c.delete(f"/api/todos/{a.json()['id']}", headers=W).status_code == 404
        assert len(c.get("/api/todos").json()["todos"]) == 2


def test_todo_links_show_the_live_issue_when_synced(tmp_path):
    with client_for(tmp_path) as c:
        c.app.state.poller.store.put(repo_key("o/web"), payload("o/web", open_issues=[issue(1, title="Broken footer")]))
        t = c.post("/api/todos", json={"scope": "web", "title": "Fix it", "link": "https://github.com/o/web/issues/1"}, headers=W).json()
        assert t["link"]["title"] == "Broken footer" and t["link"]["state"] == "open"


def test_todo_writes_need_the_header_and_a_known_scope(tmp_path):
    with client_for(tmp_path) as c:
        assert c.post("/api/todos", json={"title": "x"}).status_code == 403
        assert c.post("/api/todos", json={"title": "x"}, headers={"X-Devhub": "0"}).status_code == 403
        assert c.post("/api/todos", json={"scope": "nope", "title": "x"}, headers=W).status_code == 404
        assert c.post("/api/todos", json={"title": ""}, headers=W).status_code == 422
        assert c.post("/api/todos", json={"title": "x", "link": "#4"}, headers=W).status_code == 422  # global needs owner/repo#4
        assert c.post("/api/todos", json={"title": "x", "link": "o/web#4"}, headers=W).status_code == 201
        t = c.post("/api/todos", json={"title": "y"}, headers=W).json()
        assert c.delete(f"/api/todos/{t['id']}").status_code == 403
        assert c.patch(f"/api/todos/{t['id']}", json={"done": True}).status_code == 403
        assert c.get("/api/todos", params={"scope": "nope"}).status_code == 404


def test_a_rebound_host_name_cannot_read_or_write(tmp_path):
    """DNS rebinding: a site that points its own name at this machine counts as same-origin."""
    evil = {"Host": "rebind.example.com:8770"}
    with client_for(tmp_path) as c:
        assert c.get("/api/overview", headers=evil).status_code == 403
        assert c.post("/api/todos", json={"title": "x"}, headers={**W, **evil}).status_code == 403
        assert c.get("/api/overview", headers={"Host": "127.0.0.1:8770"}).status_code == 200


@pytest.mark.parametrize("host, own", [
    ("localhost:8770", True), ("127.0.0.1:8770", True), ("[::1]:8770", True), ("nas", True),
    ("nas.local", True), ("NAS.tail1234.ts.net", True), ("hub.example.com", True),
    ("other.example.com", False), ("127.0.0.1.example.com", False), ("evilts.net", False), ("", False), ("[", False),
])
def test_own_host_names(host, own):
    assert is_own_host(host, ("hub.example.com",)) is own


def test_allowed_hosts_come_from_the_environment(monkeypatch):
    from devhub.config import parse
    monkeypatch.setenv("HUB_ALLOWED_HOSTS", " Hub.example.com, b.example.com ,")
    assert parse({"apps": [{"id": "a", "name": "A", "repo": "o/a"}]}).allowed_hosts == ("hub.example.com", "b.example.com")
