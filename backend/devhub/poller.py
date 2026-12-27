"""Background polling. Each repo and each app's health checks refresh on their
own interval and write their result (or their error) to the store; the API
only reads the store, except when you press Refresh."""

from __future__ import annotations

import asyncio
import fnmatch
import logging
import time
from collections import OrderedDict
from typing import Any

from . import apps, collect, health
from .config import App, HubConfig
from .github import GitHub
from .store import Store

log = logging.getLogger("devhub.poller")

MAX_FILE_BYTES = 1_000_000
# An on-demand refresh reuses a poll that started this recently (or is still
# running) instead of starting another, so a burst of clicks costs one poll.
REFRESH_REUSE_SECONDS = 5
# Below this many requests left in the hour, on-demand refreshes wait for the loop.
REFRESH_MIN_RATE = 200


def repo_key(repo: str) -> str:
    return f"repo:{repo}"


def health_key(app_id: str) -> str:
    return f"health:{app_id}"


def _merge_runs(*answers: dict[str, Any]) -> list[dict[str, Any]]:
    seen: dict[int, dict[str, Any]] = {}
    for answer in answers:
        for run in answer.get("workflow_runs", []):
            seen.setdefault(run["id"], run)
    return sorted(seen.values(), key=lambda run: run["created_at"], reverse=True)


class Poller:
    def __init__(self, config: HubConfig, store: Store, gh: GitHub):
        self.config = config
        self.store = store
        self.gh = gh
        self.heads: dict[str, str] = {}               # repo -> default-branch head sha
        self.trees: dict[str, dict[str, int]] = {}    # repo -> {path: size}, only for repos with docs
        self._file_cache: OrderedDict[tuple[str, str, str], bytes] = OrderedDict()
        self._locks: dict[str, asyncio.Lock] = {}
        self._started: dict[str, float] = {}

    # --- what to fetch -------------------------------------------------------

    def _apps_for(self, repo: str) -> list[App]:
        return [a for a in self.config.apps if repo in a.repos]

    def _wants_tree(self, repo: str) -> bool:
        return any(d.repo == repo for a in self._apps_for(repo) for d in a.docs)

    def _max_pages(self, repo: str) -> int:
        return max((a.max_issue_pages for a in self._apps_for(repo)), default=5)

    # --- GitHub --------------------------------------------------------------

    async def poll_repo(self, r: str) -> None:
        gh = self.gh
        repo = await gh.get(f"/repos/{r}")
        branch = repo["default_branch"]
        commits = await gh.get(f"/repos/{r}/commits", sha=branch, per_page=30)
        if commits and commits[0]["sha"] != self.heads.get(r):
            if self._wants_tree(r):
                await self.refresh_tree(r, commits[0]["sha"])
            self.heads[r] = commits[0]["sha"]

        pages = self._max_pages(r)
        pr_pages = min(pages, 3)
        open_issues, closed_issues, open_prs, closed_prs, milestones, runs, branch_runs, releases = await asyncio.gather(
            gh.get_all(f"/repos/{r}/issues", max_pages=pages, state="open", sort="updated", direction="desc"),
            gh.get(f"/repos/{r}/issues", state="closed", sort="updated", direction="desc", per_page=30),
            gh.get_all(f"/repos/{r}/pulls", max_pages=pr_pages, state="open", sort="updated", direction="desc"),
            gh.get(f"/repos/{r}/pulls", state="closed", sort="updated", direction="desc", per_page=30),
            gh.get(f"/repos/{r}/milestones", state="all", per_page=50),
            gh.get(f"/repos/{r}/actions/runs", per_page=50),
            # Busy repos push the default branch's runs out of the newest 50; ask for them directly.
            gh.get(f"/repos/{r}/actions/runs", branch=branch, per_page=10),
            gh.get(f"/repos/{r}/releases", per_page=10),
        )
        payload = collect.build_repo_payload(
            repo=repo, open_issues_raw=open_issues, closed_issues_raw=closed_issues,
            open_prs_raw=open_prs, closed_prs_raw=closed_prs, milestones_raw=milestones,
            runs_raw=_merge_runs(runs, branch_runs), commits_raw=commits, releases_raw=releases,
            issues_truncated=len(open_issues) >= pages * 100, prs_truncated=len(open_prs) >= pr_pages * 100,
        )
        self.store.put(repo_key(r), payload)

    async def refresh_tree(self, r: str, sha: str) -> None:
        tree = await self.gh.get(f"/repos/{r}/git/trees/{sha}", recursive=1)
        self.trees[r] = {t["path"]: t.get("size", 0) for t in tree.get("tree", []) if t["type"] == "blob"}
        log.info("%s: file list refreshed at %s", r, sha[:7])

    async def _poll_repo_locked(self, r: str, unless_started_after: float | None = None) -> None:
        lock = self._locks.setdefault(r, asyncio.Lock())
        async with lock:
            last = self._started.get(r)
            if unless_started_after is not None and last is not None and last >= unless_started_after:
                return  # a poll that started recently enough just finished; its data is in the store
            self._started[r] = time.monotonic()
            await self.poll_repo(r)

    async def poll_all_repos(self) -> None:
        for r in self.config.repos:  # one repo at a time is gentler on the rate limit
            await self._run(repo_key(r), lambda r=r: self._poll_repo_locked(r))
        self.record_metrics()

    async def refresh(self, app_id: str | None = None) -> None:
        """Poll now, for the Refresh button: one app's repos, or all of them.
        Shares a poll that started within the last few seconds rather than queueing another."""
        rate = self.gh.rate_remaining
        if rate is not None and rate < REFRESH_MIN_RATE:
            return
        app = self.config.app(app_id) if app_id else None
        repos = list(app.repos) if app else self.config.repos
        since = time.monotonic() - REFRESH_REUSE_SECONDS
        await asyncio.gather(*(self._run(repo_key(r), lambda r=r: self._poll_repo_locked(r, unless_started_after=since))
                               for r in repos))
        self.record_metrics()

    # --- reading the store ---------------------------------------------------

    def payloads(self, app: App) -> dict[str, dict[str, Any] | None]:
        return {r: (self.store.get(repo_key(r)) or {}).get("data") for r in app.repos}

    def health_results(self, app: App) -> list[dict[str, Any]] | None:
        snap = self.store.get(health_key(app.id))
        return (snap or {}).get("data")

    def record_metrics(self) -> None:
        for app in self.config.apps:
            payloads = self.payloads(app)
            if any(payloads.values()):
                self.store.record_metrics(apps.metrics(apps.summary(app, payloads, self.health_results(app))))

    # --- docs ----------------------------------------------------------------

    def docs(self, app: App) -> list[dict[str, Any]]:
        """The app's docs that exist at each repo's current head, in config order."""
        out: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for spec in app.docs:
            tree = self.trees.get(spec.repo, {})
            if any(ch in spec.pattern for ch in "*?["):
                matches = sorted(p for p in tree if fnmatch.fnmatchcase(p, spec.pattern))
            else:
                matches = [spec.pattern] if spec.pattern in tree else []
            for path in matches:
                if (spec.repo, path) not in seen:
                    seen.add((spec.repo, path))
                    out.append({"repo": spec.repo, "path": path, "size": tree[path]})
        return out

    async def doc(self, app: App, repo: str, path: str) -> bytes | None:
        """One doc's bytes at the head, but only if it is one of the app's docs."""
        entry = next((d for d in self.docs(app) if d["repo"] == repo and d["path"] == path), None)
        if entry is None:
            return None
        if entry["size"] > MAX_FILE_BYTES:
            raise ValueError("file too large to display")
        sha = self.heads[repo]
        key = (repo, sha, path)
        if key in self._file_cache:
            self._file_cache.move_to_end(key)
            return self._file_cache[key]
        data = await self.gh.raw_file(repo, path, sha)
        if data is not None:
            self._file_cache[key] = data
            while len(self._file_cache) > 100:
                self._file_cache.popitem(last=False)
        return data

    # --- health --------------------------------------------------------------

    async def poll_health(self) -> None:
        for app in self.config.apps:
            if app.health:
                await self._run(health_key(app.id), lambda app=app: self._check(app))

    async def _check(self, app: App) -> None:
        self.store.put(health_key(app.id), await health.check_all(app.health))

    # --- loop ------------------------------------------------------------------

    async def _run(self, source: str, fn: Any) -> None:
        try:
            await fn()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 — any failure is recorded, never fatal
            log.warning("%s poll failed: %s", source, exc)
            self.store.put_error(source, f"{type(exc).__name__}: {exc}")

    async def _loop(self, fn: Any, interval: int) -> None:
        while True:
            await fn()
            await asyncio.sleep(interval)

    async def run(self) -> None:
        await asyncio.gather(
            self._loop(self.poll_all_repos, self.config.poll_seconds),
            self._loop(self.poll_health, self.config.health_poll_seconds),
        )
