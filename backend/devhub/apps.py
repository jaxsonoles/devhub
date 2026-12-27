"""Turn per-repo payloads into per-app views, using each app's own labels.

Pure functions over `collect.build_repo_payload` output and an `App` config.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from .collect import parse_time
from .config import App

NO_PRIORITY = 99


def _names(item: dict[str, Any]) -> set[str]:
    return {lb["name"].lower() for lb in item.get("labels", [])}


def has_label(item: dict[str, Any], names: tuple[str, ...] | set[str]) -> bool:
    wanted = {n.lower() for n in names}
    return bool(_names(item) & wanted)


def priority_of(item: dict[str, Any], app: App) -> int | None:
    """The most urgent priority label, else a P0-P3 field in the body."""
    ranks = [app.labels.priority[n] for n in _names(item) if n in app.labels.priority]
    if ranks:
        return min(ranks)
    return item.get("body_priority")


def agent_reason(item: dict[str, Any], app: App, text: str = "") -> str | None:
    """Why this PR or commit counts as agent work, or None."""
    author = item.get("author") or ""
    if author and author.lower() in {a.lower() for a in app.agents.authors}:
        return "author"
    if app.agents.any_bot and author.endswith("[bot]"):
        return "author"
    if item.get("labels") and has_label(item, app.labels.agent):
        return "label"
    haystack = (text or item.get("body") or "").lower()
    if any(m.lower() in haystack for m in app.agents.markers):
        return "marker"
    return None


def _repos(payloads: dict[str, dict[str, Any] | None], app: App) -> list[dict[str, Any]]:
    return [payloads[r] for r in app.repos if payloads.get(r)]


def needs_you(app: App, payloads: dict[str, dict[str, Any] | None]) -> list[dict[str, Any]]:
    """Open issues and PRs carrying one of the app's needs-you labels: most
    urgent first, then what unblocks the most, then oldest."""
    items: list[dict[str, Any]] = []
    for p in _repos(payloads, app):
        for i in p["open_issues"]:
            if has_label(i, app.labels.needs_you):
                items.append({**i, "kind": "issue", "priority": priority_of(i, app)})
        for pr in p["open_prs"]:
            if has_label(pr, app.labels.needs_you):
                items.append({**pr, "kind": "pr", "priority": priority_of(pr, app), "blocking": 0, "due": None})
    items.sort(key=lambda i: (NO_PRIORITY if i["priority"] is None else i["priority"], -i.get("blocking", 0), i["created_at"]))
    return items


def agent_activity(app: App, payloads: dict[str, dict[str, Any] | None], now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    week_ago = now - timedelta(days=7)
    open_prs, merged, closed_unmerged, commits = [], [], [], []
    for p in _repos(payloads, app):
        for pr in p["open_prs"]:
            if why := agent_reason(pr, app):
                open_prs.append({**pr, "agent_reason": why})
        for pr in p["recently_closed_prs"]:
            if why := agent_reason(pr, app):
                (merged if pr["merged_at"] else closed_unmerged).append({**pr, "agent_reason": why})
        for c in p["commits"]:
            if why := agent_reason(c, app, text=f"{c['message']}\n{c.get('body', '')}"):
                commits.append({**c, "agent_reason": why})
    merged.sort(key=lambda x: x["merged_at"], reverse=True)
    commits.sort(key=lambda x: x["date"], reverse=True)
    open_prs.sort(key=lambda x: x["updated_at"], reverse=True)
    by_author: dict[str, dict[str, int]] = {}
    for pr in open_prs:
        by_author.setdefault(pr["author"] or "unknown", {"open": 0, "merged": 0})["open"] += 1
    for pr in merged:
        by_author.setdefault(pr["author"] or "unknown", {"open": 0, "merged": 0})["merged"] += 1
    decided = len(merged) + len(closed_unmerged)
    return {
        "open_prs": open_prs,
        "merged_prs": merged,
        "closed_unmerged": len(closed_unmerged),
        "commits": commits,
        "merged_7d": sum(1 for pr in merged if parse_time(pr["merged_at"]) >= week_ago),
        # Of the agent PRs that were closed recently, how many were merged.
        "merge_rate": round(100 * len(merged) / decided) if decided else None,
        "by_author": sorted(({"author": a, **c} for a, c in by_author.items()),
                            key=lambda e: (-(e["open"] + e["merged"]), e["author"])),
    }


def pipeline(app: App, payloads: dict[str, dict[str, Any] | None]) -> list[dict[str, Any]]:
    if not app.labels.pipeline:
        return []
    issues = [i for p in _repos(payloads, app) for i in p["open_issues"]]
    columns, staged = [], set()
    for label, title in app.labels.pipeline:
        items = [i for i in issues if has_label(i, {label})]
        staged.update((i["repo"], i["number"]) for i in items)
        columns.append({"id": label, "title": title, "count": len(items),
                        "items": [{"repo": i["repo"], "number": i["number"], "title": i["title"], "url": i["url"]} for i in items[:25]]})
    backlog = sum(1 for i in issues if (i["repo"], i["number"]) not in staged)
    columns.insert(0, {"id": "backlog", "title": "Backlog", "count": backlog, "items": []})
    return columns


def areas(app: App, payloads: dict[str, dict[str, Any] | None]) -> list[dict[str, Any]]:
    skip = {n.lower() for n in (*app.labels.needs_you, *app.labels.agent, *app.labels.priority)}
    prefixes = tuple(p.lower() for p in app.labels.process_prefixes)
    counts: dict[str, dict[str, Any]] = {}
    for p in _repos(payloads, app):
        for issue in p["open_issues"]:
            for label in issue["labels"]:
                low = label["name"].lower()
                if low in skip or low.startswith(prefixes):
                    continue
                entry = counts.setdefault(low, {"name": label["name"], "color": label["color"], "count": 0})
                entry["count"] += 1
    return sorted(counts.values(), key=lambda e: (-e["count"], e["name"].lower()))[:15]


def activity(app: App, payloads: dict[str, dict[str, Any] | None], limit: int = 40) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for p in _repos(payloads, app):
        repo = p["repo"]["full_name"]
        for i in p["recently_closed_issues"]:
            if i["closed_at"]:
                kind = "issue_not_planned" if i["state_reason"] == "not_planned" else "issue_closed"
                events.append({"kind": kind, "at": i["closed_at"], "repo": repo, "number": i["number"], "title": i["title"], "url": i["url"]})
        for i in p["open_issues"]:
            events.append({"kind": "issue_opened", "at": i["created_at"], "repo": repo, "number": i["number"], "title": i["title"], "url": i["url"]})
        for pr in p["recently_closed_prs"]:
            if pr["merged_at"]:
                events.append({"kind": "pr_merged", "at": pr["merged_at"], "repo": repo, "number": pr["number"], "title": pr["title"],
                               "url": pr["url"], "agent": agent_reason(pr, app) is not None})
        for c in p["commits"]:
            if c["message"].startswith("Merge "):
                continue  # the merged PR is already its own event
            events.append({"kind": "commit", "at": c["date"], "repo": repo, "number": None, "title": c["message"], "url": c["url"],
                           "sha": c["sha"][:7], "agent": agent_reason(c, app, text=f"{c['message']}\n{c.get('body', '')}") is not None})
    events.sort(key=lambda e: e["at"], reverse=True)
    return events[:limit]


def _health_summary(health: list[dict[str, Any]] | None) -> dict[str, Any]:
    targets = health or []
    return {"total": len(targets), "up": sum(1 for t in targets if t.get("up")),
            "cert_min_days": min((t["cert_days_left"] for t in targets if t.get("cert_days_left") is not None), default=None)}


def _worst_ci(states: list[str]) -> str:
    for s in ("failing", "running", "passing", "cancelled"):
        if s in states:
            return s
    return "none"


def summary(app: App, payloads: dict[str, dict[str, Any] | None], health: list[dict[str, Any]] | None,
            now: datetime | None = None) -> dict[str, Any]:
    repos = _repos(payloads, app)
    releases = sorted((p["latest_release"] for p in repos if p.get("latest_release") and p["latest_release"].get("published_at")),
                      key=lambda r: r["published_at"], reverse=True)
    milestones = sorted((m for p in repos for m in p["milestones"] if m["state"] == "open"),
                        key=lambda m: (m["due_on"] is None, m["due_on"] or "", -m["percent"]))
    agents = agent_activity(app, payloads, now)
    ci = [{"repo": p["repo"]["full_name"], "branch": p["repo"]["default_branch"], "state": p["ci"]["state"],
           "url": (p["ci"]["latest_finished"] or {}).get("url")} for p in repos]
    return {
        "id": app.id,
        "name": app.name,
        "description": app.description,
        "url": app.url,
        "repos": list(app.repos),
        "synced_repos": len(repos),
        "open_issues": sum(len(p["open_issues"]) for p in repos),
        "issues_truncated": any(p.get("issues_truncated") for p in repos),
        "open_prs": sum(len(p["open_prs"]) for p in repos),
        "prs_truncated": any(p.get("prs_truncated") for p in repos),
        "needs_you": len(needs_you(app, payloads)),
        "agent_open_prs": len(agents["open_prs"]),
        "agent_merged_7d": agents["merged_7d"],
        "ci": ci,
        "ci_state": _worst_ci([c["state"] for c in ci]),
        "latest_release": releases[0] if releases else None,
        "milestone": milestones[0] if milestones else None,
        "health": _health_summary(health),
        "last_push": max((p["repo"]["pushed_at"] for p in repos if p["repo"].get("pushed_at")), default=None),
    }


def detail(app: App, payloads: dict[str, dict[str, Any] | None], health: list[dict[str, Any]] | None,
           now: datetime | None = None) -> dict[str, Any]:
    repos = _repos(payloads, app)
    return {
        "summary": summary(app, payloads, health, now),
        "labels": {"needs_you": list(app.labels.needs_you), "agent": list(app.labels.agent),
                   "pipeline": [{"label": lb, "title": t} for lb, t in app.labels.pipeline]},
        "repos": [{**p["repo"], "ci": p["ci"], "head": p["head"], "latest_release": p["latest_release"],
                   "open_issues": len(p["open_issues"]), "open_prs": len(p["open_prs"])} for p in repos],
        "needs_you": needs_you(app, payloads),
        "agents": agent_activity(app, payloads, now),
        "open_prs": sorted((pr for p in repos for pr in p["open_prs"]), key=lambda pr: pr["updated_at"], reverse=True),
        "open_issues": sorted((i for p in repos for i in p["open_issues"]), key=lambda i: i["updated_at"], reverse=True)[:100],
        "milestones": [m for p in repos for m in p["milestones"]],
        "releases": sorted((r for p in repos for r in p["releases"] if r.get("published_at")),
                           key=lambda r: r["published_at"], reverse=True)[:10],
        "runs": sorted((r | {"repo": p["repo"]["full_name"]} for p in repos for r in p["runs"]),
                       key=lambda r: r["created_at"], reverse=True)[:30],
        "pipeline": pipeline(app, payloads),
        "areas": areas(app, payloads),
        "activity": activity(app, payloads),
        "health": health or [],
    }


def metrics(s: dict[str, Any]) -> dict[str, float]:
    """Numbers worth a history line, keyed by app."""
    values: dict[str, float] = {
        f"{s['id']}:open_issues": s["open_issues"],
        f"{s['id']}:open_prs": s["open_prs"],
        f"{s['id']}:needs_you": s["needs_you"],
        f"{s['id']}:agent_open_prs": s["agent_open_prs"],
    }
    if m := s.get("milestone"):
        values[f"{s['id']}:milestone:{m['repo']}#{m['number']}:percent"] = m["percent"]
    return values
