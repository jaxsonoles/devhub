# devhub

A self-hosted dashboard for the GitHub repos behind your apps. You list your apps in
one YAML file, and devhub shows each one's open issues and PRs, CI on the default
branch, milestones and releases, the queue of things waiting on *you*, what bots and
AI coding agents are shipping, uptime and TLS checks, and the repo docs you care
about. It also keeps a personal to-do list per app.

It never writes to GitHub. Your to-do list and its own snapshots and metric
history live in a local SQLite file, and that file is the only thing it writes.

![All apps](docs/screenshots/01-all-apps.png)

| Needs you | My to-dos |
|---|---|
| ![Needs-you queue](docs/screenshots/03-needs-you-vite.png) | ![To-dos](docs/screenshots/04-todos.png) |

*Screenshots use [`examples/demo.hub.yaml`](examples/demo.hub.yaml), pointed at
Flask/Click, HTTPX and Vite. Their maintainers' labels stand in for "needs you".*

## What it shows

| Page | Shows |
|---|---|
| **All apps** | One card per app: open issues and PRs, needs-you count, agent PRs, CI per repo, latest release, the nearest milestone, and health-check status. Totals across every app sit on top. |
| **App › Overview** | Repos table (CI, issues, PRs, release, last push), open milestones with progress, an optional label-based pipeline board, open PRs with their CI state, recent activity, and open issues by label. |
| **App › Needs you** | Open issues and PRs carrying one of the app's `needs_you` labels. Sorted by priority (a priority label or a `Priority: P1` line in the body), then by how many issues each one unblocks (GitHub issue dependencies), then by age. Includes "Start here", "Coming due" (dates like `before 2027-02-11` in titles) and a one-click **To-do** button. |
| **App › Agents** | PRs and commits by bot or AI-agent accounts, PRs with an agent label, and anything whose text has an agent marker (for example a `Co-Authored-By: Claude` trailer). Shows open agent PRs with CI, recently merged ones, merge rate, and counts by author. |
| **App › Health** | Status code, response time, and TLS certificate expiry for each configured URL. |
| **App › Docs** | The markdown files you list (paths or globs), rendered from the default branch's head. |
| **App › To-dos / My to-dos** | Your own lists, one global and one per app. Add, complete, rename, delete, drag (or use the arrow buttons) to reorder, and link an item to an issue or PR. Linked items show the issue's live title and state. |

## Quickstart

You need Python 3.12+ and Node 22+ (or just Docker).

```bash
git clone https://github.com/<you>/devhub && cd devhub
cp hub.example.yaml hub.yaml          # then list your own apps (see below)

# frontend
cd frontend && npm ci && npm run build && cd ..

# backend
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e "./backend[dev]"
python -m devhub --check                          # validate hub.yaml
python -m devhub                                  # http://127.0.0.1:8770
```

To try it on public repos first: `python -m devhub --config examples/demo.hub.yaml`.

### GitHub token

devhub looks for a token in this order: `GITHUB_TOKEN`, `GH_TOKEN`, then
`gh auth token` (the GitHub CLI's signed-in account). It reads the token at startup,
keeps it in memory, and never writes it to disk, logs it, or sends it to the browser.
Without a token, public repos still work at GitHub's anonymous limit of 60 requests
an hour.

For anything long-running, use a **fine-grained personal access token** limited to
the repos in your config, with **read-only** access to Contents, Issues, Pull
requests, Actions and Metadata. devhub blocks every non-GET request on its own; a
read-only token makes GitHub enforce that too.

### Docker

```bash
cp hub.example.yaml hub.yaml && cp .env.example .env   # set GITHUB_TOKEN in .env
mkdir -p data && sudo chown 10001 data                  # Linux only: the container's user
docker compose up -d --build                            # http://127.0.0.1:8770
```

`hub.yaml` is mounted read-only. `./data/hub.db` holds the snapshots, metric history
and your to-dos, so it survives rebuilds. The port is bound to loopback only:
devhub has no login, so put it behind a VPN (for example `tailscale serve`) or an
authenticating reverse proxy if you want to reach it from other devices. A systemd
user unit for machines without Docker is in [`deploy/devhub.service`](deploy/devhub.service).

## Config reference

`hub.yaml` (or `$HUB_CONFIG`, or `--config`). Only `apps[].repos` is required.
[`hub.example.yaml`](hub.example.yaml) has every key with comments.

```yaml
title: My apps
settings:
  poll_seconds: 60            # per repo, min 15
  health_poll_seconds: 300    # min 30
  db_path: data/hub.db        # relative to this file; $HUB_DB_PATH overrides
defaults:                     # merged into every app; app keys override per key
  labels: { needs_you: [needs-you] }
apps:
  - id: storefront            # lowercase, digits, dashes; used in URLs
    name: Storefront
    repos: [your-org/storefront-web, your-org/storefront-api]
    health: [{ name: Website, url: "https://shop.example.com" }]
    docs: [README.md, "docs/*.md", "your-org/storefront-api:RUNBOOK.md"]
```

| Key | Default | Meaning |
|---|---|---|
| `apps[].id` | slug of `name` | URL id. `global` is reserved. |
| `apps[].name` | repo name | Display name. |
| `apps[].description`, `url` | none | Shown in the app header. |
| `apps[].repos` | **required** | `owner/name` list. The first is the app's primary repo (used for bare `#123` links). Repos shared between apps are polled once. |
| `apps[].health[]` | none | `{name, url, expect}`, or just a URL string. `expect: ok` needs a 2xx/3xx answer; `expect: reachable` accepts anything below 500 (for APIs that answer 401/404 without a key). |
| `apps[].docs[]` | none | Paths or `fnmatch` globs at the default branch's head. Prefix `owner/repo:` to read from another of the app's repos. Only listed files can be fetched. |
| `apps[].max_issue_pages` | `5` | Read at most this many pages of 100 open issues (PRs are capped at 3 pages). Counts show `+` when capped. |
| `labels.needs_you` | `needs-you`, `needs:human`, `needs-human`, `blocked-on-owner` | Labels that put an issue or PR in "Needs you". |
| `labels.agent` | `agent`, `ai-generated`, `ai-agent` | Labels that mark a PR as agent work. |
| `labels.priority` | `p0`-`p3`, `priority: high`, ... | Label to rank map (case-insensitive, lower is more urgent). Replaces the default map when set. |
| `labels.pipeline` | none | Ordered `{label, title}` columns for the pipeline board. |
| `labels.process_prefixes` | `status:`, `stage:`, `priority:`, ... | Labels left out of "Open issues by label". |
| `agents.authors` | Copilot, claude[bot], Devin, Codex, Cursor, Dependabot, Renovate, ... | Logins whose PRs and commits are agent work. |
| `agents.any_bot` | `true` | Also count every `*[bot]` login. |
| `agents.markers` | `Co-Authored-By: Claude`, `Generated with Claude Code`, `Co-authored-by: Copilot`, ... | Text in a commit message or PR body that marks agent work. |

Environment: `GITHUB_TOKEN` / `GH_TOKEN`, `HUB_CONFIG`, `HUB_DB_PATH`,
`HUB_STATIC_DIR`, `HUB_HOST` (default `127.0.0.1`), `HUB_PORT` (default `8770`),
`HUB_ALLOWED_HOSTS` (comma-separated names devhub answers to behind your own domain),
`DEVHUB_NO_GH_CLI=1` to skip the `gh` fallback.

## How it stays read-only

- `backend/devhub/github.py` installs an httpx request hook that raises before any
  non-GET/HEAD request leaves the process. The health checker uses the same hook.
  `tests/test_readonly.py` sends POST/PUT/PATCH/DELETE through the client and
  asserts nothing reaches the network, and it parses every module to check that
  every httpx client carries the hook.
- The only non-GET routes are `/api/todos*`. A test enumerates every route and
  fails if a write route appears anywhere else, and another exercises every to-do
  write and asserts no outbound request was made.
- To-do writes need an `X-Devhub: 1` header. Browsers can't add a custom header
  cross-site without a CORS preflight, and devhub answers none, so another site
  can't post to your list.
- The API answers only when the `Host` header is an IP address, `localhost` or
  another name without a dot, a `.local` or `.ts.net` name, or one listed in
  `HUB_ALLOWED_HOSTS`. This stops DNS rebinding. It is not a login: don't expose
  devhub beyond loopback without one in front.
- Markdown is rendered without raw HTML, and images in it become links instead of
  being fetched. The docs endpoint only serves files that match your `docs:` list
  at the current head. The UI uses system fonts and inline icons, so the page
  makes no third-party requests.
- Polls use ETags, so unchanged answers come back as 304s, which don't count
  against GitHub's rate limit. A failed poll keeps the last good data and shows
  the error next to it.

## API

| Route | Returns |
|---|---|
| `GET /api/health` | Liveness, app/repo counts, rate limit left |
| `GET /api/hub` | Configured apps (no secrets) |
| `GET /api/overview[?refresh=1]` | One summary per app. `refresh=1` polls GitHub first (waits up to 15 s; a poll in the last 5 s is reused). |
| `GET /api/apps/{id}[?refresh=1]` | Everything an app's pages render |
| `GET /api/apps/{id}/docs`, `GET /api/apps/{id}/doc?repo=&path=` | The app's doc list, one doc's text |
| `GET /api/history?name=&days=` | Metric history, for example `web:needs_you` |
| `GET /api/todos[?scope=]` | To-dos (`global` or an app id), with live issue state for links |
| `POST /api/todos`, `PATCH /api/todos/{id}`, `DELETE /api/todos/{id}`, `POST /api/todos/reorder` | Local to-do writes (SQLite only; need `X-Devhub: 1`) |

## Develop

```bash
cd backend && python -m pytest          # 91 tests
cd frontend && npm test && npm run build
cd frontend && npm run dev              # Vite on :5173, proxies /api to :8770
```

```
backend/devhub/
  config.py   hub.yaml loading and validation (pure)
  github.py   GET-only GitHub client with ETag caching
  collect.py  GitHub payloads -> one repo's shapes (pure, label-agnostic)
  apps.py     repo shapes + an app's labels -> needs-you, agents, pipeline, summary (pure)
  poller.py   background refresh per repo and per app's health checks; docs
  health.py   uptime and TLS checks
  store.py    SQLite: snapshots, metric history, to-dos
  auth.py     token lookup (env, then gh CLI)
  main.py     FastAPI app
frontend/src/
  App.tsx, route.ts, api.ts, format.ts, todos.ts, styles.css
  components/ ui.tsx, Markdown.tsx, TodoList.tsx
  views/      Home, AppPage, AppOverview, NeedsYou, Agents, Health, Docs, AllTodos
```

## How it was built

devhub was built with an AI coding agent (Claude Code) from a written spec. It
generalizes a private, single-repo dashboard I'd built the same way for one of my
own apps. The agent studied that project, ported its GitHub client, read-only
guard, polling and tests, replaced its hard-coded repo and labels with the
`hub.yaml` model, and added the to-do lists, agent-activity detection and a new
neutral UI. It then ran both test suites and checked every page against real public
repos (the screenshots above). I set the requirements and constraints: read-only
toward GitHub, no secrets in the repo, no third-party requests from the page,
honest staleness. The tests are the contract, so read them the way you'd read any
contributor's code.

## License

[MIT](LICENSE)
