"""Load and validate `hub.yaml`.

The file lists your apps. Each app has one or more GitHub repos, and optionally
health-check URLs, docs to render, and its own label conventions. A top-level
`defaults:` block applies to every app; an app's own `labels:` / `agents:`
override it key by key.

Everything here is pure (no network), so it is tested directly.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

# Defaults are deliberately generic: nobody has to adopt anyone else's labels.
DEFAULT_LABELS: dict[str, Any] = {
    # An open issue or PR with any of these is waiting on you, not on code.
    "needs_you": ["needs-you", "needs:human", "needs-human", "blocked-on-owner"],
    # Work done by (or for) an AI coding agent, even if a human opened the PR.
    "agent": ["agent", "ai-generated", "ai-agent"],
    # Label name (case-insensitive) -> rank. Lower is more urgent.
    "priority": {
        "p0": 0, "priority:critical": 0, "priority: critical": 0, "critical": 0,
        "p1": 1, "priority:high": 1, "priority: high": 1, "high priority": 1,
        "p2": 2, "priority:medium": 2, "priority: medium": 2,
        "p3": 3, "priority:low": 3, "priority: low": 3, "low priority": 3,
    },
    # Optional board columns: [{label, title}], in order. Empty means no board.
    "pipeline": [],
    # Label prefixes that describe process, not product area ("Issues by area").
    "process_prefixes": ["status:", "stage:", "priority:", "type:", "needs:", "triage:", "p0", "p1", "p2", "p3"],
}

DEFAULT_AGENTS: dict[str, Any] = {
    # GitHub logins whose PRs and commits count as agent work.
    "authors": [
        "Copilot", "copilot-swe-agent[bot]", "claude[bot]", "devin-ai-integration[bot]",
        "chatgpt-codex-connector[bot]", "cursor[bot]", "sweep-ai[bot]",
        "dependabot[bot]", "renovate[bot]", "github-actions[bot]", "pre-commit-ci[bot]",
    ],
    # Treat every `*[bot]` login as an agent too.
    "any_bot": True,
    # Text in a commit message or PR body that marks agent-written work.
    "markers": [
        "Co-Authored-By: Claude", "Generated with [Claude Code]", "Generated with Claude Code",
        "Co-authored-by: Copilot", "Co-authored-by: openai-codex", "Co-authored-by: Cursor Agent",
    ],
}


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class HealthTarget:
    name: str
    url: str
    # "ok": up means a 2xx/3xx answer. "reachable": any answer below 500 counts
    # (APIs that reject anonymous requests with 401/404 are still up).
    expect: str = "ok"


@dataclass(frozen=True)
class DocSpec:
    repo: str
    pattern: str  # a path, or an fnmatch glob such as docs/*.md


@dataclass(frozen=True)
class Labels:
    needs_you: tuple[str, ...]
    agent: tuple[str, ...]
    priority: dict[str, int]
    pipeline: tuple[tuple[str, str], ...]
    process_prefixes: tuple[str, ...]


@dataclass(frozen=True)
class Agents:
    authors: tuple[str, ...]
    any_bot: bool
    markers: tuple[str, ...]


@dataclass(frozen=True)
class App:
    id: str
    name: str
    repos: tuple[str, ...]
    description: str = ""
    url: str | None = None
    health: tuple[HealthTarget, ...] = ()
    docs: tuple[DocSpec, ...] = ()
    labels: Labels = field(default_factory=lambda: _labels({}))
    agents: Agents = field(default_factory=lambda: _agents({}))
    max_issue_pages: int = 5

    @property
    def primary_repo(self) -> str:
        return self.repos[0]


@dataclass(frozen=True)
class HubConfig:
    apps: tuple[App, ...]
    title: str = "devhub"
    poll_seconds: int = 60
    health_poll_seconds: int = 300
    db_path: Path = Path("data/hub.db")
    static_dir: Path | None = None
    source: Path | None = None
    allowed_hosts: tuple[str, ...] = ()

    def app(self, app_id: str) -> App | None:
        return next((a for a in self.apps if a.id == app_id), None)

    @property
    def repos(self) -> list[str]:
        """Every repo, once, in config order (two apps may share one)."""
        seen: dict[str, None] = {}
        for a in self.apps:
            for r in a.repos:
                seen.setdefault(r, None)
        return list(seen)


def _str_list(value: Any, where: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{where} must be a list of strings")
    return tuple(value)


def _merge(base: dict[str, Any], override: dict[str, Any] | None, where: str) -> dict[str, Any]:
    if override is None:
        return dict(base)
    if not isinstance(override, dict):
        raise ConfigError(f"{where} must be a mapping")
    unknown = set(override) - set(base)
    if unknown:
        raise ConfigError(f"{where}: unknown key(s) {', '.join(sorted(unknown))}")
    return {**base, **override}


def _labels(raw: dict[str, Any], where: str = "labels") -> Labels:
    merged = _merge(DEFAULT_LABELS, raw, where)
    priority = merged["priority"] or {}
    if not isinstance(priority, dict) or not all(isinstance(v, int) for v in priority.values()):
        raise ConfigError(f"{where}.priority must map label names to integers")
    pipeline = []
    for i, col in enumerate(merged["pipeline"] or []):
        if isinstance(col, str):
            col = {"label": col}
        if not isinstance(col, dict) or not isinstance(col.get("label"), str):
            raise ConfigError(f"{where}.pipeline[{i}] needs a `label`")
        pipeline.append((col["label"], str(col.get("title") or col["label"])))
    return Labels(
        needs_you=_str_list(merged["needs_you"], f"{where}.needs_you"),
        agent=_str_list(merged["agent"], f"{where}.agent"),
        priority={str(k).lower(): v for k, v in priority.items()},
        pipeline=tuple(pipeline),
        process_prefixes=_str_list(merged["process_prefixes"], f"{where}.process_prefixes"),
    )


def _agents(raw: dict[str, Any], where: str = "agents") -> Agents:
    merged = _merge(DEFAULT_AGENTS, raw, where)
    return Agents(
        authors=_str_list(merged["authors"], f"{where}.authors"),
        any_bot=bool(merged["any_bot"]),
        markers=_str_list(merged["markers"], f"{where}.markers"),
    )


def _health(raw: Any, where: str) -> tuple[HealthTarget, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ConfigError(f"{where} must be a list")
    targets = []
    for i, item in enumerate(raw):
        if isinstance(item, str):
            item = {"url": item}
        if not isinstance(item, dict) or not isinstance(item.get("url"), str):
            raise ConfigError(f"{where}[{i}] needs a `url`")
        url = item["url"]
        if not url.startswith(("https://", "http://")):
            raise ConfigError(f"{where}[{i}].url must start with http:// or https://")
        expect = item.get("expect", "ok")
        if expect not in ("ok", "reachable"):
            raise ConfigError(f"{where}[{i}].expect must be `ok` or `reachable`")
        targets.append(HealthTarget(name=str(item.get("name") or url), url=url, expect=expect))
    return tuple(targets)


def _docs(raw: Any, repos: tuple[str, ...], where: str) -> tuple[DocSpec, ...]:
    specs = []
    for i, item in enumerate(_str_list(raw, where)):
        # "owner/repo:path" picks another of the app's repos; plain paths use the first.
        repo, sep, path = item.partition(":")
        if sep and _REPO.match(repo):
            if repo not in repos:
                raise ConfigError(f"{where}[{i}]: {repo} is not one of this app's repos")
        else:
            repo, path = repos[0], item
        path = path.lstrip("/")
        if not path or ".." in path.split("/"):
            raise ConfigError(f"{where}[{i}]: bad path {item!r}")
        specs.append(DocSpec(repo=repo, pattern=path))
    return tuple(specs)


def _app(raw: Any, i: int, defaults: dict[str, Any]) -> App:
    where = f"apps[{i}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be a mapping")
    known = {"id", "name", "description", "url", "repos", "repo", "health", "docs", "labels", "agents", "max_issue_pages"}
    if unknown := set(raw) - known:
        raise ConfigError(f"{where}: unknown key(s) {', '.join(sorted(unknown))}")
    repos = _str_list(raw.get("repos") or raw.get("repo"), f"{where}.repos")
    if not repos:
        raise ConfigError(f"{where} needs at least one repo (owner/name)")
    for r in repos:
        if not _REPO.match(r):
            raise ConfigError(f"{where}.repos: {r!r} is not owner/name")
    name = str(raw.get("name") or repos[0].split("/")[1])
    app_id = str(raw.get("id") or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"))
    if not _SLUG.match(app_id) or app_id == "global":
        raise ConfigError(f"{where}.id {app_id!r} must be lowercase letters, digits and dashes (and not `global`)")
    labels_raw = {**(defaults.get("labels") or {}), **(raw.get("labels") or {})}
    agents_raw = {**(defaults.get("agents") or {}), **(raw.get("agents") or {})}
    pages = raw.get("max_issue_pages", defaults.get("max_issue_pages", 5))
    if not isinstance(pages, int) or not 1 <= pages <= 20:
        raise ConfigError(f"{where}.max_issue_pages must be 1-20")
    return App(
        id=app_id,
        name=name,
        repos=repos,
        description=str(raw.get("description") or ""),
        url=raw.get("url"),
        health=_health(raw.get("health"), f"{where}.health"),
        docs=_docs(raw.get("docs"), repos, f"{where}.docs"),
        labels=_labels(labels_raw, f"{where}.labels"),
        agents=_agents(agents_raw, f"{where}.agents"),
        max_issue_pages=pages,
    )


def parse(data: Any, source: Path | None = None) -> HubConfig:
    if not isinstance(data, dict):
        raise ConfigError("hub.yaml must be a mapping with an `apps:` list")
    if unknown := set(data) - {"title", "settings", "defaults", "apps"}:
        raise ConfigError(f"unknown top-level key(s) {', '.join(sorted(unknown))}")
    settings = data.get("settings") or {}
    defaults = data.get("defaults") or {}
    if not isinstance(settings, dict) or not isinstance(defaults, dict):
        raise ConfigError("`settings` and `defaults` must be mappings")
    apps_raw = data.get("apps")
    if not isinstance(apps_raw, list) or not apps_raw:
        raise ConfigError("`apps:` must list at least one app")
    apps = tuple(_app(a, i, defaults) for i, a in enumerate(apps_raw))
    ids = [a.id for a in apps]
    if dupes := sorted({x for x in ids if ids.count(x) > 1}):
        raise ConfigError(f"duplicate app id(s): {', '.join(dupes)}")

    poll = int(settings.get("poll_seconds", 60))
    health_poll = int(settings.get("health_poll_seconds", 300))
    if poll < 15 or health_poll < 30:
        raise ConfigError("poll_seconds must be >= 15 and health_poll_seconds >= 30")
    base = source.parent if source else Path.cwd()
    db = Path(os.environ.get("HUB_DB_PATH") or settings.get("db_path") or "data/hub.db")
    static = os.environ.get("HUB_STATIC_DIR") or settings.get("static_dir")
    return HubConfig(
        apps=apps,
        title=str(data.get("title") or "devhub"),
        poll_seconds=poll,
        health_poll_seconds=health_poll,
        db_path=db if db.is_absolute() else base / db,
        static_dir=(Path(static) if Path(static).is_absolute() else base / static) if static else None,
        source=source,
        allowed_hosts=tuple(h.strip().lower() for h in os.environ.get("HUB_ALLOWED_HOSTS", "").split(",") if h.strip()),
    )


def load(path: Path | str | None = None) -> HubConfig:
    """Read the config from `path`, else $HUB_CONFIG, else ./hub.yaml."""
    p = Path(path or os.environ.get("HUB_CONFIG") or "hub.yaml").expanduser()
    if not p.is_file():
        raise ConfigError(f"no config at {p}. Copy hub.example.yaml to hub.yaml (or set HUB_CONFIG) and list your apps.")
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"{p}: invalid YAML: {exc}") from exc
    return parse(data, p.resolve())
