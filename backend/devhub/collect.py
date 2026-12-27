"""Shape raw GitHub API payloads into what one repo's dashboard shows.

Everything here is label-agnostic: a repo can belong to more than one app, and
each app reads labels its own way (see `apps.py`). Pure functions, tested
against fixtures rather than the network.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

# The human-task convention "**Priority:** P1" or a "### Priority" section with P0-P3.
_PRIORITY = re.compile(r"Priority[:*\s]*P([0-3])\b")
# "... before 2027-02-11" / "... by 2027-01-05" in a title is a deadline.
_DUE = re.compile(r"\b(?:before|by|due)\s+(\d{4}-\d{2}-\d{2})\b", re.I)
BODY_LIMIT = 4000


def issue_priority(body: str) -> int | None:
    m = _PRIORITY.search(body or "")
    return int(m.group(1)) if m else None


def issue_due(title: str) -> str | None:
    m = _DUE.search(title or "")
    return m.group(1) if m else None


def _labels(raw: dict[str, Any]) -> list[dict[str, str]]:
    return [{"name": lb["name"], "color": lb.get("color", "")} for lb in raw.get("labels", [])]


def is_pull_request(raw_issue: dict[str, Any]) -> bool:
    return "pull_request" in raw_issue


def issue_view(raw: dict[str, Any], repo: str) -> dict[str, Any]:
    body = raw.get("body") or ""
    deps = raw.get("issue_dependencies_summary") or {}
    return {
        "repo": repo,
        "number": raw["number"],
        "title": raw["title"],
        "url": raw["html_url"],
        "state": raw["state"],
        "labels": _labels(raw),
        "milestone": (raw.get("milestone") or {}).get("title"),
        "author": (raw.get("user") or {}).get("login"),
        "assignees": [a["login"] for a in raw.get("assignees") or [] if a.get("login")],
        "comments": raw.get("comments", 0),
        "created_at": raw["created_at"],
        "updated_at": raw["updated_at"],
        "closed_at": raw.get("closed_at"),
        "state_reason": raw.get("state_reason"),
        "body": body[:BODY_LIMIT],
        "blocked_by": deps.get("blocked_by", 0),
        "blocking": deps.get("blocking", 0),
        "body_priority": issue_priority(body),
        "due": issue_due(raw["title"]),
    }


def run_view(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": raw["id"],
        "name": raw.get("name") or raw.get("display_title"),
        "title": raw.get("display_title"),
        "branch": raw.get("head_branch"),
        "sha": raw.get("head_sha"),
        "event": raw.get("event"),
        "status": raw.get("status"),
        "conclusion": raw.get("conclusion"),
        "url": raw["html_url"],
        "created_at": raw["created_at"],
        "actor": (raw.get("actor") or {}).get("login"),
    }


def ci_state(run: dict[str, Any] | None) -> str:
    """One word for a run: passing, failing, running, cancelled or none."""
    if run is None:
        return "none"
    if run["status"] != "completed":
        return "running"
    return {
        "success": "passing",
        "failure": "failing",
        "timed_out": "failing",
        "startup_failure": "failing",
        "cancelled": "cancelled",
        "skipped": "cancelled",
        "neutral": "passing",
    }.get(run["conclusion"] or "", "failing")


def latest_run_for(sha: str, branch: str, runs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The newest run on this exact commit, else the newest on its branch."""
    by_sha = [r for r in runs if r["sha"] == sha]
    pool = by_sha or [r for r in runs if r["branch"] == branch]
    return max(pool, key=lambda r: r["created_at"], default=None)


def pr_view(raw: dict[str, Any], runs: list[dict[str, Any]], repo: str) -> dict[str, Any]:
    run = latest_run_for(raw["head"]["sha"], raw["head"]["ref"], runs) if raw["state"] == "open" else None
    return {
        "repo": repo,
        "number": raw["number"],
        "title": raw["title"],
        "url": raw["html_url"],
        "state": raw["state"],
        "draft": raw.get("draft", False),
        "merged_at": raw.get("merged_at"),
        "closed_at": raw.get("closed_at"),
        "created_at": raw["created_at"],
        "updated_at": raw["updated_at"],
        "author": (raw.get("user") or {}).get("login"),
        "head": raw["head"]["ref"],
        "base": raw["base"]["ref"],
        "labels": _labels(raw),
        "body": (raw.get("body") or "")[:BODY_LIMIT],
        "ci": ci_state(run),
        "ci_url": run["url"] if run else None,
    }


def milestone_view(raw: dict[str, Any], repo: str) -> dict[str, Any]:
    open_, closed = raw["open_issues"], raw["closed_issues"]
    total = open_ + closed
    return {
        "repo": repo,
        "number": raw["number"],
        "title": raw["title"],
        "description": raw.get("description") or "",
        "state": raw["state"],
        "open": open_,
        "closed": closed,
        "percent": round(100 * closed / total, 1) if total else 0.0,
        "due_on": raw.get("due_on"),
        "url": raw["html_url"],
    }


def commit_view(raw: dict[str, Any], repo: str) -> dict[str, Any]:
    commit = raw["commit"]
    subject, _, body = commit["message"].partition("\n")
    return {
        "repo": repo,
        "sha": raw["sha"],
        "message": subject,
        "body": body.strip()[:BODY_LIMIT],
        "author": (raw.get("author") or {}).get("login") or commit["author"]["name"],
        "date": commit["committer"]["date"],
        "url": raw["html_url"],
    }


def release_view(raw: dict[str, Any], repo: str) -> dict[str, Any]:
    return {
        "repo": repo,
        "tag": raw["tag_name"],
        "name": raw.get("name"),
        "url": raw["html_url"],
        "published_at": raw.get("published_at"),
        "prerelease": raw.get("prerelease", False),
        "draft": raw.get("draft", False),
    }


def default_branch_ci(runs: list[dict[str, Any]], branch: str) -> dict[str, Any]:
    """CI on the default branch: the newest run, and the newest finished one."""
    on_branch = sorted((r for r in runs if r["branch"] == branch), key=lambda r: r["created_at"], reverse=True)
    finished = next((r for r in on_branch if r["status"] == "completed"), None)
    return {
        "latest": on_branch[0] if on_branch else None,
        "latest_finished": finished,
        "state": ci_state(finished),
        "running": any(r["status"] != "completed" for r in on_branch[:3]),
    }


def build_repo_payload(
    *,
    repo: dict[str, Any],
    open_issues_raw: list[dict[str, Any]],
    closed_issues_raw: list[dict[str, Any]],
    open_prs_raw: list[dict[str, Any]],
    closed_prs_raw: list[dict[str, Any]],
    milestones_raw: list[dict[str, Any]],
    runs_raw: list[dict[str, Any]],
    commits_raw: list[dict[str, Any]],
    releases_raw: list[dict[str, Any]],
    issues_truncated: bool = False,
    prs_truncated: bool = False,
) -> dict[str, Any]:
    name = repo["full_name"]
    branch = repo["default_branch"]
    runs = [run_view(r) for r in runs_raw]
    commits = [commit_view(c, name) for c in commits_raw]
    releases = [release_view(r, name) for r in releases_raw if not r.get("draft")]
    return {
        "repo": {
            "full_name": name,
            "url": repo["html_url"],
            "description": repo.get("description") or "",
            "private": repo.get("private", False),
            "archived": repo.get("archived", False),
            "default_branch": branch,
            "pushed_at": repo.get("pushed_at"),
            "stars": repo.get("stargazers_count", 0),
            # GitHub's own count includes PRs; ours below are split.
            "open_issues_and_prs": repo.get("open_issues_count", 0),
        },
        "head": commits[0] if commits else None,
        "milestones": sorted((milestone_view(m, name) for m in milestones_raw),
                             key=lambda m: (m["state"] != "open", m["number"])),
        "open_issues": [issue_view(i, name) for i in open_issues_raw if not is_pull_request(i)],
        "issues_truncated": issues_truncated,
        "recently_closed_issues": [issue_view(i, name) for i in closed_issues_raw if not is_pull_request(i)],
        "open_prs": [pr_view(p, runs, name) for p in open_prs_raw],
        "prs_truncated": prs_truncated,
        "recently_closed_prs": [pr_view(p, runs, name) for p in closed_prs_raw],
        "runs": runs[:30],
        "ci": default_branch_ci(runs, branch),
        "commits": commits,
        "releases": releases,
        "latest_release": next((r for r in releases if not r["prerelease"]), releases[0] if releases else None),
    }


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
