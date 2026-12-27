"""Per-app views across several repos, each app with its own labels."""

from datetime import UTC, datetime

from devhub import apps, config
from fixtures import commit, issue, payload, pr, run

NOW = datetime(2026, 11, 10, tzinfo=UTC)


def two_apps():
    return config.parse({"apps": [
        {"id": "web", "repos": ["o/web", "o/shared"],
         "labels": {"needs_you": ["needs-you"], "pipeline": [{"label": "status:ready", "title": "Ready"}]}},
        {"id": "cli", "repos": ["o/cli", "o/shared"],
         "labels": {"needs_you": ["blocked-on-me"], "priority": {"urgent": 0, "soon": 1}},
         "agents": {"authors": ["my-agent"], "any_bot": False, "markers": ["[agent-run]"]}},
    ]})


def payloads():
    return {
        "o/web": payload("o/web",
                         open_issues=[issue(1, ["needs-you", "P2"], created="2026-11-01T00:00:00Z"),
                                      issue(2, ["needs-you", "P0"], created="2026-11-05T00:00:00Z"),
                                      issue(3, ["needs-you"], created="2026-10-01T00:00:00Z"),
                                      issue(4, ["status:ready", "checkout"]), issue(5, ["checkout"])],
                         open_prs=[pr(20, author="dependabot[bot]"), pr(21, labels=["agent"]), pr(22)],
                         closed_prs=[pr(30, state="closed", merged="2026-11-09T00:00:00Z", author="Copilot"),
                                     pr(31, state="closed", merged=None, author="renovate[bot]"),
                                     pr(32, state="closed", merged="2026-10-01T00:00:00Z", author="claude[bot]")],
                         runs=[run(1, "x", "main", conclusion="success")],
                         commits=[commit("a" * 40, "fix: y\n\nCo-Authored-By: Claude <noreply@anthropic.com>"),
                                  commit("b" * 40, "docs: z")],
                         milestones=[{"number": 1, "title": "Launch", "state": "open", "open_issues": 1,
                                      "closed_issues": 3, "html_url": "u", "due_on": "2026-12-01T00:00:00Z"}],
                         releases=[{"tag_name": "v1.2.0", "html_url": "u", "published_at": "2026-11-01T00:00:00Z"}]),
        "o/shared": payload("o/shared",
                            open_issues=[issue(7, ["needs-you"]), issue(8, ["blocked-on-me", "soon"])],
                            open_prs=[pr(40, labels=["blocked-on-me"]), pr(41, author="my-agent"),
                                      pr(42, body="Did the thing. [agent-run]")],
                            runs=[run(2, "y", "main", conclusion="failure")],
                            releases=[{"tag_name": "lib-0.4", "html_url": "u", "published_at": "2026-11-07T00:00:00Z"}]),
        "o/cli": None,  # not synced yet
    }


def test_needs_you_uses_each_apps_own_labels_across_its_repos():
    web, cli = two_apps().apps
    assert [(i["repo"], i["number"]) for i in apps.needs_you(web, payloads())] == [
        ("o/web", 2), ("o/web", 1), ("o/web", 3), ("o/shared", 7)]  # P0, P2, then no priority by age
    cli_items = apps.needs_you(cli, payloads())
    assert [(i["kind"], i["number"], i["priority"]) for i in cli_items] == [("issue", 8, 1), ("pr", 40, None)]


def test_body_priority_is_the_fallback_and_blockers_break_ties():
    web = two_apps().apps[0]
    p = {"o/web": payload("o/web", open_issues=[
        issue(1, ["needs-you"], body="**Priority:** P1", created="2026-11-03T00:00:00Z"),
        issue(2, ["needs-you"], body="**Priority:** P1", blocking=4, created="2026-11-04T00:00:00Z"),
        issue(3, ["needs-you", "p0"], body="**Priority:** P3"),  # a label beats the body
    ])}
    assert [(i["number"], i["priority"]) for i in apps.needs_you(web, p)] == [(3, 0), (2, 1), (1, 1)]


def test_agent_activity_by_author_label_and_marker():
    web, cli = two_apps().apps
    a = apps.agent_activity(web, payloads(), NOW)
    assert [x["number"] for x in a["open_prs"]] == [20, 21]
    assert {x["number"]: x["agent_reason"] for x in a["open_prs"]} == {20: "author", 21: "label"}
    assert [x["number"] for x in a["merged_prs"]] == [30, 32]
    assert a["merged_7d"] == 1 and a["closed_unmerged"] == 1 and a["merge_rate"] == 67
    assert [c["sha"][0] for c in a["commits"]] == ["a"]  # Claude co-author trailer
    assert {e["author"] for e in a["by_author"]} == {"dependabot[bot]", "alice", "Copilot", "claude[bot]"}

    c = apps.agent_activity(cli, payloads(), NOW)  # custom authors and markers, any_bot off
    assert sorted(x["number"] for x in c["open_prs"]) == [41, 42]
    assert c["merge_rate"] is None


def test_pipeline_is_optional_and_counts_a_backlog():
    web, cli = two_apps().apps
    cols = {c["id"]: c["count"] for c in apps.pipeline(web, payloads())}
    assert cols == {"backlog": 6, "status:ready": 1}
    assert apps.pipeline(cli, payloads()) == []


def test_areas_leave_out_process_labels():
    web, cli = two_apps().apps
    # web's own process labels (needs-you, P0, P2, status:*) are left out; another app's are not its business.
    assert [(a["name"], a["count"]) for a in apps.areas(web, payloads())] == [("checkout", 2), ("blocked-on-me", 1), ("soon", 1)]
    assert [a["name"] for a in apps.areas(cli, payloads())] == ["needs-you"]


def test_summary_aggregates_across_repos_and_tolerates_unsynced_ones():
    web, cli = two_apps().apps
    health = [{"name": "Site", "up": True, "cert_days_left": 40}, {"name": "API", "up": False, "cert_days_left": 12}]
    s = apps.summary(web, payloads(), health, NOW)
    assert (s["open_issues"], s["open_prs"], s["needs_you"]) == (7, 6, 4)
    assert s["ci_state"] == "failing"  # the worst repo wins
    assert s["latest_release"]["tag"] == "lib-0.4"  # newest across repos
    assert s["milestone"]["title"] == "Launch" and s["milestone"]["percent"] == 75.0
    assert s["health"] == {"total": 2, "up": 1, "cert_min_days": 12}
    assert s["synced_repos"] == 2

    c = apps.summary(cli, payloads(), None, NOW)
    assert c["synced_repos"] == 1 and c["health"]["total"] == 0
    assert c["open_issues"] == 2  # only o/shared has synced


def test_detail_and_metrics():
    web = two_apps().apps[0]
    d = apps.detail(web, payloads(), None, NOW)
    assert [r["full_name"] for r in d["repos"]] == ["o/web", "o/shared"]
    assert d["labels"]["needs_you"] == ["needs-you"]
    kinds = {e["kind"] for e in d["activity"]}
    assert {"pr_merged", "issue_opened", "commit"} <= kinds
    assert any(e.get("agent") for e in d["activity"] if e["kind"] == "commit")
    m = apps.metrics(d["summary"])
    assert m["web:needs_you"] == 4 and m["web:milestone:o/web#1:percent"] == 75.0
