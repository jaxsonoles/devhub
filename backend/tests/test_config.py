from pathlib import Path

import pytest

from devhub import config
from devhub.config import ConfigError, parse

ROOT = Path(__file__).resolve().parent.parent.parent


def test_minimal_app_gets_generic_defaults():
    cfg = parse({"apps": [{"repos": ["acme/storefront"]}]})
    app = cfg.apps[0]
    assert (app.id, app.name, app.repos) == ("storefront", "storefront", ("acme/storefront",))
    assert "needs-you" in app.labels.needs_you
    assert app.labels.priority["p0"] == 0 and app.labels.pipeline == ()
    assert "dependabot[bot]" in app.agents.authors and app.agents.any_bot is True
    assert cfg.poll_seconds == 60 and cfg.health_poll_seconds == 300


def test_defaults_block_and_app_overrides_merge_per_key():
    cfg = parse({
        "defaults": {"labels": {"needs_you": ["owner"], "agent": ["bot-work"]}, "agents": {"any_bot": False}},
        "apps": [
            {"id": "a", "repos": ["o/a"]},
            {"id": "b", "repos": ["o/b"], "labels": {"needs_you": ["b-owner"], "pipeline": [{"label": "ready", "title": "Ready"}, "doing"]}},
        ],
    })
    a, b = cfg.apps
    assert a.labels.needs_you == ("owner",) and a.labels.agent == ("bot-work",) and a.agents.any_bot is False
    assert b.labels.needs_you == ("b-owner",) and b.labels.agent == ("bot-work",)
    assert b.labels.pipeline == (("ready", "Ready"), ("doing", "doing"))


def test_docs_resolve_to_the_first_repo_unless_prefixed():
    cfg = parse({"apps": [{"id": "x", "repos": ["o/app", "o/infra"], "docs": ["README.md", "/docs/*.md", "o/infra:RUNBOOK.md"]}]})
    assert [(d.repo, d.pattern) for d in cfg.apps[0].docs] == [
        ("o/app", "README.md"), ("o/app", "docs/*.md"), ("o/infra", "RUNBOOK.md")]


def test_health_targets_accept_strings_and_mappings():
    cfg = parse({"apps": [{"id": "x", "repos": ["o/a"], "health": [
        "https://a.example", {"name": "API", "url": "https://api.a.example/health", "expect": "reachable"}]}]})
    h = cfg.apps[0].health
    assert (h[0].name, h[0].expect) == ("https://a.example", "ok")
    assert (h[1].name, h[1].expect) == ("API", "reachable")


def test_repos_shared_between_apps_are_polled_once():
    cfg = parse({"apps": [{"id": "a", "repos": ["o/a", "o/lib"]}, {"id": "b", "repos": ["o/b", "o/lib"]}]})
    assert cfg.repos == ["o/a", "o/lib", "o/b"]
    assert cfg.app("b").primary_repo == "o/b" and cfg.app("zzz") is None


@pytest.mark.parametrize(("data", "message"), [
    ({}, "at least one app"),
    ({"apps": []}, "at least one app"),
    ({"apps": [{"name": "x"}]}, "at least one repo"),
    ({"apps": [{"repos": ["not-a-repo"]}]}, "owner/name"),
    ({"apps": [{"id": "Bad Id", "repos": ["o/a"]}]}, "lowercase"),
    ({"apps": [{"id": "global", "repos": ["o/a"]}]}, "global"),
    ({"apps": [{"id": "a", "repos": ["o/a"]}, {"id": "a", "repos": ["o/b"]}]}, "duplicate"),
    ({"apps": [{"repos": ["o/a"], "health": [{"url": "ftp://x"}]}]}, "http"),
    ({"apps": [{"repos": ["o/a"], "health": [{"url": "https://x", "expect": "maybe"}]}]}, "expect"),
    ({"apps": [{"repos": ["o/a"], "docs": ["../etc/passwd"]}]}, "bad path"),
    ({"apps": [{"repos": ["o/a"], "docs": ["o/other:README.md"]}]}, "not one of this app's repos"),
    ({"apps": [{"repos": ["o/a"], "labels": {"needs_me": ["x"]}}]}, "unknown key"),
    ({"apps": [{"repos": ["o/a"], "labels": {"priority": {"p0": "high"}}}]}, "integers"),
    ({"apps": [{"repos": ["o/a"], "colour": "red"}]}, "unknown key"),
    ({"apps": [{"repos": ["o/a"]}], "settings": {"poll_seconds": 1}}, "poll_seconds"),
    ({"aps": []}, "unknown top-level"),
])
def test_bad_configs_fail_with_a_useful_message(data, message):
    with pytest.raises(ConfigError, match=message):
        parse(data)


def test_load_reports_missing_and_invalid_files(tmp_path):
    with pytest.raises(ConfigError, match="Copy hub.example.yaml"):
        config.load(tmp_path / "nope.yaml")
    bad = tmp_path / "hub.yaml"
    bad.write_text("apps: [\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid YAML"):
        config.load(bad)


def test_db_path_is_relative_to_the_config_file(tmp_path, monkeypatch):
    monkeypatch.delenv("HUB_DB_PATH", raising=False)
    f = tmp_path / "hub.yaml"
    f.write_text("apps:\n  - repos: [o/a]\n", encoding="utf-8")
    assert config.load(f).db_path == tmp_path / "data" / "hub.db"
    monkeypatch.setenv("HUB_DB_PATH", str(tmp_path / "elsewhere.db"))
    assert config.load(f).db_path == tmp_path / "elsewhere.db"


@pytest.mark.parametrize("name", ["hub.example.yaml", "examples/demo.hub.yaml", "examples/pipeline.hub.yaml"])
def test_shipped_example_configs_are_valid(name):
    cfg = config.load(ROOT / name)
    assert cfg.apps
