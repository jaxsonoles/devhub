"""Raw GitHub API shapes for tests."""


def issue(number, labels=(), pr=False, **kw):
    raw = {
        "number": number, "title": kw.get("title", f"Issue {number}"), "html_url": f"https://gh/{number}",
        "state": kw.get("state", "open"), "labels": [{"name": n, "color": "000000"} for n in labels],
        "created_at": kw.get("created", "2026-11-01T00:00:00Z"), "updated_at": kw.get("updated", "2026-11-02T00:00:00Z"),
        "closed_at": kw.get("closed"), "state_reason": kw.get("reason"), "user": {"login": kw.get("author", "alice")},
        "comments": 0, "body": kw.get("body", ""),
    }
    if "blocking" in kw or "blocked_by" in kw:
        raw["issue_dependencies_summary"] = {"blocking": kw.get("blocking", 0), "blocked_by": kw.get("blocked_by", 0)}
    if pr:
        raw["pull_request"] = {}
    return raw


def run(id_, sha, branch, status="completed", conclusion="success", created="2026-11-08T10:00:00Z"):
    return {"id": id_, "name": "CI", "display_title": "t", "head_branch": branch, "head_sha": sha, "event": "push",
            "status": status, "conclusion": conclusion, "html_url": f"https://gh/runs/{id_}", "created_at": created}


def pr(number, sha="s", branch="b", draft=False, state="open", merged=None, author="alice", labels=(), body=None,
       updated="2026-11-02T00:00:00Z", created="2026-11-01T00:00:00Z"):
    return {"number": number, "title": f"PR {number}", "html_url": f"https://gh/pr/{number}", "state": state, "draft": draft,
            "merged_at": merged, "closed_at": merged, "created_at": created, "updated_at": updated,
            "user": {"login": author}, "head": {"ref": branch, "sha": sha}, "base": {"ref": "main"},
            "labels": [{"name": n, "color": "000000"} for n in labels], "body": body}


def commit(sha, message, login="alice", date="2026-11-01T00:00:00Z"):
    return {"sha": sha, "html_url": f"https://gh/c/{sha}", "author": {"login": login} if login else None,
            "commit": {"message": message, "author": {"name": "A"}, "committer": {"date": date}}}


def repo(full_name, branch="main"):
    return {"full_name": full_name, "html_url": f"https://github.com/{full_name}", "private": False,
            "default_branch": branch, "pushed_at": "2026-11-08T00:00:00Z", "description": "d", "stargazers_count": 5}


def payload(full_name, **kw):
    """A repo payload built the same way the poller builds one."""
    from devhub import collect

    return collect.build_repo_payload(
        repo=repo(full_name), open_issues_raw=kw.get("open_issues", []), closed_issues_raw=kw.get("closed_issues", []),
        open_prs_raw=kw.get("open_prs", []), closed_prs_raw=kw.get("closed_prs", []),
        milestones_raw=kw.get("milestones", []), runs_raw=kw.get("runs", []), commits_raw=kw.get("commits", []),
        releases_raw=kw.get("releases", []),
    )
