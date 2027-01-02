"""FastAPI app: a JSON API over the store, plus the built frontend.

Everything under /api is GET-only, with one exception: /api/todos, your local
to-do list, which only ever touches the SQLite file. Nothing here can write to
GitHub (see github.py and tests/test_readonly.py).
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, apps, auth, config as config_mod
from .config import App, HubConfig
from .github import GitHub, GitHubError
from .poller import Poller, health_key, repo_key
from .store import Store, TodoError, now, parse_issue_ref

log = logging.getLogger("devhub")

# How long `?refresh=1` waits for GitHub before answering with what the store has.
REFRESH_WAIT_SECONDS = 15
GLOBAL = "global"
# Browsers can't send a custom header cross-site without a CORS preflight, and
# devhub answers no preflights, so requiring one blocks drive-by form posts.
WRITE_HEADER = "x-devhub"


def is_own_host(host: str, allowed: tuple[str, ...] = ()) -> bool:
    """Whether a Host header names this server. Another site can point its own
    name at this machine (DNS rebinding) and its pages then count as devhub's
    own. It can't do that with an IP address, a name without a dot, .local or
    Tailscale's ts.net, so only those and HUB_ALLOWED_HOSTS pass."""
    try:
        name = urlsplit(f"//{host}").hostname or ""
    except ValueError:
        return False
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return bool(name) and ("." not in name or name.endswith((".local", ".ts.net")) or name in allowed)


class TodoIn(BaseModel):
    scope: str = GLOBAL
    title: str = Field(min_length=1, max_length=300)
    link: str | None = None


class TodoPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    done: bool | None = None
    link: str | None = None  # "" clears it


class Reorder(BaseModel):
    scope: str
    ids: list[int]


def create_app(config: HubConfig | None = None, poller: Poller | None = None, start_polling: bool = True) -> FastAPI:
    if poller is not None:
        config = poller.config
    if config is None:
        config = config_mod.load()
    cfg: HubConfig = config
    token_source = "test"

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        nonlocal poller, token_source
        if poller is None:
            token, token_source = auth.resolve()
            log.info("GitHub token: %s", "from " + token_source if token else "none (anonymous, 60 requests/hour)")
            poller = Poller(cfg, Store(cfg.db_path), GitHub(token))
        app.state.poller = poller
        task = asyncio.create_task(poller.run()) if start_polling else None
        yield
        if task:
            task.cancel()
        await poller.gh.aclose()

    def require_own_host(request: Request) -> None:
        if not is_own_host(request.headers.get("host", ""), cfg.allowed_hosts):
            raise HTTPException(403, "unknown host name: add it to HUB_ALLOWED_HOSTS")

    app = FastAPI(title="devhub", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
                  dependencies=[Depends(require_own_host)])
    app.add_middleware(GZipMiddleware, minimum_size=2048)

    def p() -> Poller:
        return app.state.poller

    def get_app(app_id: str) -> App:
        a = cfg.app(app_id)
        if a is None:
            raise HTTPException(404, f"no app {app_id!r} in the config")
        return a

    def sync(a: App) -> dict[str, Any]:
        repos = []
        for r in a.repos:
            snap = p().store.get(repo_key(r))
            repos.append({"repo": r, **({k: snap[k] for k in ("fetched_at", "error", "error_at")} if snap
                                        else {"fetched_at": None, "error": None, "error_at": None})})
        h = p().store.get(health_key(a.id))
        return {"repos": repos,
                "health": {k: h[k] for k in ("fetched_at", "error", "error_at")} if h else None}

    def meta() -> dict[str, Any]:
        return {
            "title": cfg.title,
            "version": __version__,
            "server_time": now().isoformat(),
            "poll_seconds": cfg.poll_seconds,
            "health_poll_seconds": cfg.health_poll_seconds,
            "rate_remaining": p().gh.rate_remaining,
            "token_configured": p().gh.token_configured,
            "token_source": token_source,
        }

    async def maybe_refresh(refresh: bool, app_id: str | None = None) -> None:
        if refresh:
            try:
                await asyncio.wait_for(asyncio.shield(p().refresh(app_id)), REFRESH_WAIT_SECONDS)
            except TimeoutError:
                pass  # the store still has the last good data; the poll records its own result

    # --- read-only API ---------------------------------------------------------

    @app.get("/api/health")
    def health():
        return {"ok": True, "apps": len(cfg.apps), "repos": len(cfg.repos), **meta()}

    @app.get("/api/hub")
    def hub():
        return {
            "meta": meta(),
            "apps": [{"id": a.id, "name": a.name, "description": a.description, "url": a.url, "repos": list(a.repos),
                      "has_health": bool(a.health), "has_docs": bool(a.docs)} for a in cfg.apps],
        }

    @app.get("/api/overview")
    async def overview(refresh: bool = False):
        await maybe_refresh(refresh)
        out = []
        for a in cfg.apps:
            out.append({**apps.summary(a, p().payloads(a), p().health_results(a)), "sync": sync(a)})
        return {"meta": meta(), "apps": out}

    @app.get("/api/apps/{app_id}")
    async def app_detail(app_id: str, refresh: bool = False):
        a = get_app(app_id)
        await maybe_refresh(refresh, a.id)
        return {"meta": meta(), **apps.detail(a, p().payloads(a), p().health_results(a)), "sync": sync(a)}

    @app.get("/api/apps/{app_id}/docs")
    def app_docs(app_id: str):
        a = get_app(app_id)
        return {"docs": p().docs(a), "configured": [f"{d.repo}:{d.pattern}" for d in a.docs],
                "loaded": all(d.repo in p().trees for d in a.docs)}

    @app.get("/api/apps/{app_id}/doc")
    async def app_doc(app_id: str, repo: str, path: str):
        a = get_app(app_id)
        try:
            data = await p().doc(a, repo, path)
        except ValueError as exc:
            raise HTTPException(413, str(exc)) from exc
        except GitHubError as exc:
            raise HTTPException(502, str(exc)) from exc
        if data is None:
            raise HTTPException(404, "not one of this app's docs at the current head")
        try:
            text, binary = data.decode("utf-8"), False
        except UnicodeDecodeError:
            text, binary = "", True
        sha = p().heads.get(repo, "")
        return {"repo": repo, "path": path, "sha": sha, "size": len(data), "binary": binary,
                "text": None if binary else text, "url": f"https://github.com/{repo}/blob/{sha}/{path}"}

    @app.get("/api/history")
    def history(name: str, days: int = Query(30, ge=1, le=365)):
        return {"name": name, "points": p().store.history(name, now() - timedelta(days=days))}

    # --- local to-dos (SQLite only) ----------------------------------------------

    def check_scope(scope: str) -> App | None:
        if scope == GLOBAL:
            return None
        return get_app(scope)

    def link_of(text: str | None, a: App | None) -> tuple[str, int] | None:
        try:
            return parse_issue_ref(text or "", a.primary_repo if a else None)
        except TodoError as exc:
            raise HTTPException(422, str(exc)) from exc

    def issue_index() -> dict[tuple[str, int], dict[str, Any]]:
        index: dict[tuple[str, int], dict[str, Any]] = {}
        for r in cfg.repos:
            data = (p().store.get(repo_key(r)) or {}).get("data")
            if not data:
                continue
            for kind, key in (("issue", "open_issues"), ("issue", "recently_closed_issues"),
                              ("pr", "open_prs"), ("pr", "recently_closed_prs")):
                for i in data[key]:
                    index[(r.lower(), i["number"])] = {"kind": kind, "title": i["title"], "state": i["state"],
                                                       "merged": bool(i.get("merged_at")), "url": i["url"]}
        return index

    def enrich(todos: list[dict[str, Any]]) -> list[dict[str, Any]]:
        index = issue_index()
        for t in todos:
            if t["link"] and (live := index.get((t["link"]["repo"].lower(), t["link"]["number"]))):
                t["link"] = {**t["link"], **live}
        return todos

    def require_write_header(x_devhub: str | None = Header(default=None)) -> None:
        if x_devhub != "1":
            raise HTTPException(403, f"writes need the {WRITE_HEADER}: 1 header")

    @app.get("/api/todos")
    def list_todos(scope: str | None = None):
        if scope is not None:
            check_scope(scope)
        return {"todos": enrich(p().store.todos(scope))}

    @app.post("/api/todos", status_code=201, dependencies=[Depends(require_write_header)])
    def add_todo(body: TodoIn):
        a = check_scope(body.scope)
        try:
            todo = p().store.add_todo(body.scope, body.title, link_of(body.link, a))
        except TodoError as exc:
            raise HTTPException(422, str(exc)) from exc
        return enrich([todo])[0]

    @app.patch("/api/todos/{todo_id}", dependencies=[Depends(require_write_header)])
    def update_todo(todo_id: int, body: TodoPatch):
        existing = p().store.todo(todo_id)
        if existing is None:
            raise HTTPException(404, "no such to-do")
        a = check_scope(existing["scope"]) if existing["scope"] != GLOBAL else None
        link: Any = False if body.link is None else link_of(body.link, a)
        try:
            todo = p().store.update_todo(todo_id, title=body.title, done=body.done, link=link)
        except TodoError as exc:
            raise HTTPException(422, str(exc)) from exc
        return enrich([todo])[0]  # type: ignore[list-item]

    @app.delete("/api/todos/{todo_id}", status_code=204, dependencies=[Depends(require_write_header)])
    def delete_todo(todo_id: int):
        if not p().store.delete_todo(todo_id):
            raise HTTPException(404, "no such to-do")

    @app.post("/api/todos/reorder", dependencies=[Depends(require_write_header)])
    def reorder(body: Reorder):
        check_scope(body.scope)
        try:
            return {"todos": enrich(p().store.reorder_todos(body.scope, body.ids))}
        except TodoError as exc:
            raise HTTPException(422, str(exc)) from exc

    static = cfg.static_dir or Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    if static.is_dir():
        app.mount("/", StaticFiles(directory=static, html=True), name="frontend")

    return app


def build() -> FastAPI:
    """Entry point for `uvicorn devhub.main:build --factory`."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return create_app()
