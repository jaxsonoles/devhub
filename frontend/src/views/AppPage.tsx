import { usePolling, type AppDetail } from "../api";
import { TodoList } from "../components/TodoList";
import { Empty, Icon, SyncErrors } from "../components/ui";
import { appHref, type AppTab } from "../route";
import { Agents } from "./Agents";
import { AppOverview } from "./AppOverview";
import { Docs } from "./Docs";
import { Health } from "./Health";
import { NeedsYou } from "./NeedsYou";

const REFRESH_MS = 20_000;

export function AppPage({ id, tab, params, onRefreshed }: {
  id: string; tab: AppTab; params: URLSearchParams; onRefreshed: () => void;
}) {
  const detail = usePolling<AppDetail>(`/api/apps/${encodeURIComponent(id)}`, REFRESH_MS);
  const d = detail.data;
  if (!d) return detail.error ? <Empty>Couldn't load this app: {detail.error}</Empty> : <Empty>Loading…</Empty>;
  const s = d.summary;

  const tabs: [AppTab, string, number | null][] = [
    ["overview", "Overview", null],
    ["needs", "Needs you", s.needs_you],
    ["agents", "Agents", d.agents.open_prs.length],
    ["health", "Health", d.health.length || null],
    ["docs", "Docs", null],
    ["todos", "To-dos", null],
  ];
  const multi = s.repos.length > 1;

  return (
    <>
      <header className="page-head">
        <div>
          <h1>{s.name}</h1>
          {s.description && <p className="ink-2">{s.description}</p>}
          <p className="repo-links small">
            {s.repos.map((r) => <a key={r} className="mono" href={`https://github.com/${r}`} target="_blank" rel="noreferrer">{r}</a>)}
            {s.url && <a href={s.url} target="_blank" rel="noreferrer">{s.url.replace(/^https?:\/\//, "")} <Icon name="out" size={12} /></a>}
          </p>
        </div>
        <button type="button" className={`btn${detail.refreshing ? " spinning" : ""}`} disabled={detail.refreshing}
                onClick={async () => { await detail.reload(true); onRefreshed(); }}>
          <Icon name="refresh" size={14} />{detail.refreshing ? "Refreshing…" : "Refresh"}
        </button>
      </header>

      <nav className="tabs" aria-label={`${s.name} sections`}>
        {tabs.map(([t, label, count]) => (
          <a key={t} href={appHref(id, t)} aria-current={t === tab ? "page" : undefined}>
            {label}{count !== null && count > 0 && <span className={t === "needs" ? "badge" : "count"}>{count}</span>}
          </a>
        ))}
      </nav>

      <SyncErrors sync={d.sync} />
      {s.synced_repos === 0 && !d.sync.repos.some((r) => r.error) && <Empty>Waiting for the first GitHub sync…</Empty>}

      {tab === "overview" && <AppOverview d={d} multi={multi} />}
      {tab === "needs" && <NeedsYou d={d} multi={multi} />}
      {tab === "agents" && <Agents d={d} multi={multi} />}
      {tab === "health" && <Health targets={d.health} intervalSec={d.meta.health_poll_seconds} />}
      {tab === "docs" && <Docs appId={id} params={params} />}
      {tab === "todos" && (
        <div className="narrow">
          <TodoList scope={id} title={`${s.name} to-dos`} linkHint={`#123 or ${s.repos[0]}#123 (optional)`} />
        </div>
      )}
    </>
  );
}
