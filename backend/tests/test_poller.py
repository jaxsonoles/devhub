import asyncio
import re
from datetime import UTC, datetime

import httpx

from conftest import hub_config, make_poller
from devhub.poller import repo_key
from fixtures import commit, issue, pr, repo


def fake_github(calls=None, head="a" * 40):
    """Answers the poller's GETs for any repo with a small, consistent dataset."""

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if calls is not None:
            calls.append(path)
        m = re.match(r"^/repos/([^/]+/[^/]+)(/.*)?$", path)
        if not m:
            return httpx.Response(404, json={"message": "Not Found"})
        name, rest = m.group(1), m.group(2) or ""
        if rest == "":
            return httpx.Response(200, json=repo(name))
        if rest == "/commits":
            return httpx.Response(200, json=[commit(head, "feat: hello")])
        if rest.startswith("/git/trees/"):
            return httpx.Response(200, json={"tree": [
                {"path": "README.md", "type": "blob", "size": 10}, {"path": "docs/a.md", "type": "blob", "size": 5},
                {"path": "docs/b.txt", "type": "blob", "size": 5}, {"path": "docs", "type": "tree"},
                {"path": "docs/huge.md", "type": "blob", "size": 5_000_000}]})
        if rest == "/issues":
            if request.url.params.get("state") == "open":
                return httpx.Response(200, json=[issue(1, ["needs-you"]), issue(2, ["blocked-on-me"]), issue(3, pr=True)])
            return httpx.Response(200, json=[])
        if rest == "/pulls":
            return httpx.Response(200, json=[pr(3)] if request.url.params.get("state") == "open" else [])
        if rest == "/actions/runs":
            return httpx.Response(200, json={"workflow_runs": []})
        if rest in ("/milestones", "/releases"):
            return httpx.Response(200, json=[])
        if rest.startswith("/contents/"):
            return httpx.Response(200, content=f"# {rest[len('/contents/'):]}".encode())
        return httpx.Response(404, json={})

    return handler


async def test_poll_all_repos_fetches_each_shared_repo_once_and_records_metrics(tmp_path):
    calls = []
    poller = make_poller(tmp_path, fake_github(calls))
    await poller.poll_all_repos()
    repo_gets = [c for c in calls if re.fullmatch(r"/repos/o/[a-z]+", c)]
    assert sorted(repo_gets) == ["/repos/o/cli", "/repos/o/shared", "/repos/o/web"]
    assert poller.store.get(repo_key("o/web"))["data"]["open_issues"][0]["number"] == 1
    # Trees are only fetched for repos that have docs configured.
    assert [c for c in calls if "/git/trees/" in c] == ["/repos/o/web/git/trees/" + "a" * 40]
    # web's label is needs-you (o/web #1, o/shared #1); cli's is blocked-on-me (o/cli #2, o/shared #2).
    assert poller.store.history("web:needs_you", datetime(2000, 1, 1, tzinfo=UTC))[-1]["value"] == 2
    assert poller.store.history("cli:needs_you", datetime(2000, 1, 1, tzinfo=UTC))[-1]["value"] == 2
    await poller.gh.aclose()


async def test_a_failing_repo_keeps_its_last_good_data_and_does_not_stop_the_others(tmp_path):
    broken = {"on": False}
    ok = fake_github()

    def handler(request):
        if broken["on"] and request.url.path.startswith("/repos/o/web"):
            return httpx.Response(500, json={"message": "boom"})
        return ok(request)

    poller = make_poller(tmp_path, handler)
    await poller.poll_all_repos()
    broken["on"] = True
    await poller.poll_all_repos()
    web = poller.store.get(repo_key("o/web"))
    assert web["data"] is not None and "500" in web["error"]
    assert poller.store.get(repo_key("o/cli"))["error"] is None
    await poller.gh.aclose()


async def test_docs_match_globs_and_only_serve_configured_files(tmp_path):
    poller = make_poller(tmp_path, fake_github())
    await poller.poll_all_repos()
    web = poller.config.app("web")
    assert [d["path"] for d in poller.docs(web)] == ["README.md", "docs/a.md", "docs/huge.md"]
    assert await poller.doc(web, "o/web", "README.md") == b"# README.md"
    assert await poller.doc(web, "o/web", "docs/b.txt") is None        # in the tree, but not a configured doc
    assert await poller.doc(web, "o/shared", "README.md") is None      # not one of web's doc repos
    try:
        await poller.doc(web, "o/web", "docs/huge.md")
    except ValueError:
        pass
    else:
        raise AssertionError("expected a size error")
    await poller.gh.aclose()


async def test_concurrent_refreshes_share_one_poll_per_repo(tmp_path):
    poller = make_poller(tmp_path)
    calls = []

    async def poll(r):
        calls.append(r)
        await asyncio.sleep(0.05)

    poller.poll_repo = poll
    await asyncio.gather(*(poller.refresh("web") for _ in range(5)))
    assert sorted(calls) == ["o/shared", "o/web"]  # one poll each, only this app's repos
    await poller.gh.aclose()


async def test_refresh_waits_for_a_running_loop_poll_instead_of_overlapping(tmp_path):
    poller = make_poller(tmp_path)
    running, overlaps, calls = 0, [], []

    async def poll(r):
        nonlocal running
        calls.append(r)
        if r != "o/web":
            return
        running += 1
        overlaps.append(running)
        await asyncio.sleep(0.05)
        running -= 1

    poller.poll_repo = poll
    loop_poll = asyncio.create_task(poller._poll_repo_locked("o/web"))
    await asyncio.sleep(0.01)
    await poller.refresh("web")
    await loop_poll
    assert overlaps == [1]  # the loop's o/web poll started a moment ago, so the refresh reused it
    assert calls == ["o/web", "o/shared"]
    await poller.gh.aclose()


async def test_refresh_is_skipped_when_the_rate_limit_is_low(tmp_path):
    poller = make_poller(tmp_path)
    poller.gh.rate_remaining = 10
    calls = []

    async def poll(r):
        calls.append(r)

    poller.poll_repo = poll
    await poller.refresh()
    assert calls == []
    await poller.gh.aclose()


async def test_health_poll_only_checks_apps_with_targets(tmp_path, monkeypatch):
    seen = []

    async def fake_check_all(targets, **kw):
        seen.append([t.name for t in targets])
        return [{"name": t.name, "up": True} for t in targets]

    monkeypatch.setattr("devhub.poller.health.check_all", fake_check_all)
    poller = make_poller(tmp_path, cfg=hub_config(tmp_path))
    await poller.poll_health()
    assert seen == [["Site"]]
    assert poller.health_results(poller.config.app("web")) == [{"name": "Site", "up": True}]
    assert poller.health_results(poller.config.app("cli")) is None
    await poller.gh.aclose()


def test_default_branch_runs_are_merged_in_once():
    from devhub.poller import _merge_runs

    busy = {"workflow_runs": [{"id": 3, "created_at": "2026-11-03"}, {"id": 2, "created_at": "2026-11-02"}]}
    main_only = {"workflow_runs": [{"id": 2, "created_at": "2026-11-02"}, {"id": 1, "created_at": "2026-11-01"}]}
    assert [r["id"] for r in _merge_runs(busy, main_only)] == [3, 2, 1]
