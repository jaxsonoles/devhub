from devhub import collect
from fixtures import commit, issue, payload, pr, run


def test_ci_state_mapping():
    assert collect.ci_state(None) == "none"
    assert collect.ci_state({"status": "in_progress", "conclusion": None}) == "running"
    assert collect.ci_state({"status": "completed", "conclusion": "success"}) == "passing"
    assert collect.ci_state({"status": "completed", "conclusion": "failure"}) == "failing"
    assert collect.ci_state({"status": "completed", "conclusion": "cancelled"}) == "cancelled"


def test_pr_ci_prefers_exact_commit_over_newer_branch_run():
    runs = [collect.run_view(r) for r in [
        run(1, "aaa", "feat", conclusion="success", created="2026-11-08T09:00:00Z"),
        run(2, "old", "feat", conclusion="failure", created="2026-11-08T11:00:00Z"),
    ]]
    assert collect.pr_view(pr(5, "aaa", "feat"), runs, "o/r")["ci"] == "passing"
    assert collect.pr_view(pr(6, "zzz", "feat"), runs, "o/r")["ci"] == "failing"  # falls back to branch
    assert collect.pr_view(pr(7, "zzz", "other"), runs, "o/r")["ci"] == "none"


def test_milestone_percent_and_empty_milestone():
    m = collect.milestone_view({"number": 1, "title": "v1", "state": "open", "open_issues": 72,
                                "closed_issues": 42, "html_url": "u"}, "o/r")
    assert m["percent"] == 36.8 and m["repo"] == "o/r"
    empty = collect.milestone_view({"number": 2, "title": "x", "state": "open", "open_issues": 0,
                                    "closed_issues": 0, "html_url": "u"}, "o/r")
    assert empty["percent"] == 0.0


def test_repo_payload_splits_prs_from_issues_and_reads_default_branch_ci():
    p = payload(
        "o/r",
        open_issues=[issue(1, ["bug"]), issue(2), issue(9, pr=True)],
        closed_issues=[issue(4, state="closed", closed="2026-11-08T12:00:00Z")],
        open_prs=[pr(9, "s9", "b9"), pr(10, "s10", "b10", draft=True)],
        runs=[run(1, "m1", "main", conclusion="failure"), run(2, "m0", "main", status="in_progress",
                                                         created="2026-11-08T11:00:00Z")],
        commits=[commit("a" * 40, "feat: x\n\nCo-Authored-By: Claude <noreply@anthropic.com>")],
        releases=[{"tag_name": "v2.0.0-rc1", "html_url": "u", "published_at": "2026-11-05T00:00:00Z", "prerelease": True},
                  {"tag_name": "v1.9.0", "html_url": "u", "published_at": "2026-10-01T00:00:00Z"},
                  {"tag_name": "v3-draft", "html_url": "u", "draft": True}],
    )
    assert [i["number"] for i in p["open_issues"]] == [1, 2]
    assert [x["number"] for x in p["open_prs"]] == [9, 10]
    assert p["ci"]["state"] == "failing" and p["ci"]["running"] is True
    assert p["head"]["message"] == "feat: x" and "Co-Authored-By: Claude" in p["head"]["body"]
    assert [r["tag"] for r in p["releases"]] == ["v2.0.0-rc1", "v1.9.0"]  # drafts dropped
    assert p["latest_release"]["tag"] == "v1.9.0"  # newest non-prerelease


def test_priority_comes_from_a_body_field_in_either_shape():
    assert collect.issue_priority("**Category:** creds · **Priority:** P1 — blocks the release") == 1
    assert collect.issue_priority("### Priority\n\nP3. Not urgent.\n") == 3
    assert collect.issue_priority("Mentions P1 but has no priority field") is None
    assert collect.issue_priority("") is None


def test_due_date_comes_from_the_title():
    assert collect.issue_due("Renew the TLS certificate before 2027-02-11") == "2027-02-11"
    assert collect.issue_due("Follow-ups from the 2026-11-08 meeting") is None
    assert collect.issue_due("Ship it by 2027-01-05") == "2027-01-05"


def test_issue_view_carries_blockers_priority_and_due():
    v = collect.issue_view(issue(272, ["needs-you"], body="### Priority\n\nP2.", title="Renew tokens before 2027-02-11",
                                 blocking=3), "o/r")
    assert (v["blocked_by"], v["blocking"], v["body_priority"], v["due"]) == (0, 3, 2, "2027-02-11")
    bare = collect.issue_view(issue(1), "o/r")
    assert (bare["blocked_by"], bare["blocking"], bare["body_priority"], bare["due"]) == (0, 0, None, None)


def test_long_bodies_are_truncated():
    v = collect.issue_view(issue(1, body="x" * 10_000), "o/r")
    assert len(v["body"]) == collect.BODY_LIMIT
