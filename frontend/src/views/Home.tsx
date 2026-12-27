import type { AppSummary, Overview } from "../api";
import { Ago, Card, CiStatus, Empty, Icon, Meter, Stat, Status } from "../components/ui";
import { compact, pluralize, shortDay } from "../format";
import { appHref } from "../route";

export function Home({ overview, error }: { overview: Overview | null; error: string | null }) {
  if (!overview) return error ? <Empty>Can't reach the devhub API: {error}</Empty> : <Empty>Loading…</Empty>;
  const apps = overview.apps;
  const sum = (f: (a: AppSummary) => number) => apps.reduce((n, a) => n + f(a), 0);
  const checks = sum((a) => a.health.total), up = sum((a) => a.health.up);
  const failing = apps.filter((a) => a.ci_state === "failing").length;
  return (
    <>
      <header className="page-head">
        <div>
          <h1>All apps</h1>
          <p className="ink-2">{pluralize(apps.length, "app")} across {pluralize(new Set(apps.flatMap((a) => a.repos)).size, "repo")}</p>
        </div>
      </header>

      <div className="stats">
        <Stat label="Needs you" value={sum((a) => a.needs_you)} tone={sum((a) => a.needs_you) ? "accent" : undefined} sub="issues and PRs waiting on you" />
        <Stat label="Open issues" value={compact(sum((a) => a.open_issues))} sub={`${compact(sum((a) => a.open_prs))} open PRs`} />
        <Stat label="Agent PRs" value={sum((a) => a.agent_open_prs)} sub={`${sum((a) => a.agent_merged_7d)} merged in 7 days`} />
        <Stat label="CI" value={failing ? `${failing} failing` : "All green"} tone={failing ? "critical" : "good"}
              sub={`default branches of ${pluralize(sum((a) => a.ci.length), "repo")}`} />
        <Stat label="Health checks" value={checks ? `${up}/${checks} up` : "—"} tone={checks ? (up === checks ? "good" : "critical") : undefined}
              sub={checks ? "uptime and TLS" : "none configured"} />
      </div>

      <div className="app-grid">
        {apps.map((a) => <AppCard key={a.id} app={a} />)}
      </div>
    </>
  );
}

function AppCard({ app }: { app: AppSummary }) {
  const m = app.milestone;
  const synced = app.synced_repos > 0;
  const errors = app.sync.repos.filter((r) => r.error).length;
  return (
    <Card className="app-card" title={<a className="plain" href={appHref(app.id)}>{app.name}</a>}
          right={app.needs_you > 0
            ? <a className="pill pill-accent" href={appHref(app.id, "needs")}>{app.needs_you} need you</a>
            : synced && <span className="pill">Nothing waiting</span>}>
      {app.description && <p className="ink-2 small app-desc">{app.description}</p>}
      {!synced && <Empty>{errors ? "Sync failed; see the app page." : "Waiting for the first sync…"}</Empty>}
      {synced && (
        <>
          <div className="mini-stats">
            <a href={appHref(app.id)}><b>{compact(app.open_issues)}{app.issues_truncated ? "+" : ""}</b><span>issues</span></a>
            <a href={appHref(app.id)}><b>{app.open_prs}{app.prs_truncated ? "+" : ""}</b><span>PRs</span></a>
            <a href={appHref(app.id, "agents")}><b>{app.agent_open_prs}</b><span>agent PRs</span></a>
            <a href={appHref(app.id, "health")}>
              <b>{app.health.total ? `${app.health.up}/${app.health.total}` : "—"}</b><span>health</span>
            </a>
          </div>
          <ul className="kv">
            {app.ci.map((c) => (
              <li key={c.repo}><span className="mono small">{c.repo}</span><CiStatus state={c.state} url={c.url} /></li>
            ))}
            <li>
              <span className="ink-2"><Icon name="tag" size={13} /> Latest release</span>
              {app.latest_release
                ? <a href={app.latest_release.url} target="_blank" rel="noreferrer" className="mono small">{app.latest_release.tag} · {shortDay(app.latest_release.published_at)}</a>
                : <span className="muted small">none</span>}
            </li>
            {app.health.cert_min_days !== null && app.health.cert_min_days < 21 && (
              <li><span className="ink-2">TLS</span><Status tone={app.health.cert_min_days < 7 ? "critical" : "warning"} label={`expires in ${app.health.cert_min_days} days`} /></li>
            )}
          </ul>
          {m && (
            <div className="milestone">
              <div className="row between small">
                <a href={m.url} target="_blank" rel="noreferrer">{m.title}</a>
                <span className="ink-2">{m.closed}/{m.open + m.closed} · {Math.round(m.percent)}%{m.due_on && <> · due {shortDay(m.due_on)}</>}</span>
              </div>
              <Meter percent={m.percent} label={`${m.title}: ${m.percent}% done`} />
            </div>
          )}
          <div className="card-foot muted small">
            Last push <Ago iso={app.last_push} />{errors > 0 && <> · <span className="warn-text">{errors} repo sync error{errors > 1 ? "s" : ""}</span></>}
          </div>
        </>
      )}
    </Card>
  );
}
