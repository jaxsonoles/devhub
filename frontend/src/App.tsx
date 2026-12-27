import { useEffect, useState } from "react";
import { usePolling, type Overview } from "./api";
import { Ago, CI_TONE, Icon, Logo, Status } from "./components/ui";
import { appHref, useRoute } from "./route";
import { AppPage } from "./views/AppPage";
import { Home } from "./views/Home";
import { AllTodos } from "./views/AllTodos";

// Re-read devhub's own cache this often. The server polls GitHub on its own
// schedule; Refresh makes it poll right away.
const REFRESH_MS = 20_000;
type Theme = "system" | "light" | "dark";

export function App() {
  const route = useRoute();
  const overview = usePolling<Overview>("/api/overview", REFRESH_MS);
  const [theme, setTheme] = useState<Theme>(() => (localStorage.getItem("devhub-theme") as Theme) || "system");
  const [navOpen, setNavOpen] = useState(false);

  useEffect(() => {
    if (theme === "system") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("devhub-theme", theme);
  }, [theme]);

  useEffect(() => setNavOpen(false), [route]);

  const o = overview.data;
  const title = o?.meta.title ?? "devhub";
  useEffect(() => { document.title = title === "devhub" ? "devhub" : `${title} · devhub`; }, [title]);
  const lastSync = o?.apps.flatMap((a) => a.sync.repos.map((r) => r.fetched_at)).filter(Boolean).sort().at(-1) ?? null;

  return (
    <div className="shell">
      <aside className={`sidebar${navOpen ? " open" : ""}`}>
        <div className="brand-row">
          <a className="brand" href="#/">
            <Logo />
            <span className="brand-text"><b>{title}</b>{title !== "devhub" && <span>devhub</span>}</span>
          </a>
          <button type="button" className="icon-only nav-toggle" aria-label="Menu" aria-expanded={navOpen} onClick={() => setNavOpen(!navOpen)}>
            <Icon name="menu" />
          </button>
        </div>

        <nav className="nav" aria-label="Sections">
          <a className="nav-link" href="#/" aria-current={route.page === "home" ? "page" : undefined}>
            <Icon name="grid" />All apps
          </a>
          <a className="nav-link" href="#/todos" aria-current={route.page === "todos" ? "page" : undefined}>
            <Icon name="check" />My to-dos
          </a>
          <div className="nav-heading">Apps</div>
          {o?.apps.map((a) => {
            const [tone] = a.health.total && a.health.up < a.health.total ? ["critical"] : CI_TONE[a.ci_state];
            return (
              <a key={a.id} className="nav-link" href={appHref(a.id)}
                 aria-current={route.page === "app" && route.app === a.id ? "page" : undefined}>
                <span className={`dot dot-${tone}`} aria-hidden="true" />
                <span className="nav-name">{a.name}</span>
                {a.needs_you > 0 && <span className="badge" title={`${a.needs_you} waiting on you`}>{a.needs_you}</span>}
              </a>
            );
          })}
          {!o && !overview.error && <span className="nav-link muted">Loading…</span>}
        </nav>

        <div className="side-foot">
          {overview.error ? <Status tone="critical" label={`API unreachable: ${overview.error}`} />
            : <span>GitHub synced <Ago iso={lastSync} /></span>}
          {o && !o.meta.token_configured && <span className="warn-text">No GitHub token: 60 requests/hour</span>}
          {o?.meta.rate_remaining != null && <span>{o.meta.rate_remaining.toLocaleString()} API calls left this hour</span>}
          <span>Read-only toward GitHub</span>
          <div className="row gap-s">
            <button type="button" className={`btn${overview.refreshing ? " spinning" : ""}`} disabled={overview.refreshing}
                    onClick={() => void overview.reload(true)} title="Fetch the latest from GitHub now">
              <Icon name="refresh" size={14} />{overview.refreshing ? "Refreshing…" : "Refresh"}
            </button>
            <button type="button" className="btn" title="Theme"
                    onClick={() => setTheme(theme === "system" ? "dark" : theme === "dark" ? "light" : "system")}>
              <Icon name="moon" size={14} />{theme === "system" ? "Auto" : theme === "dark" ? "Dark" : "Light"}
            </button>
          </div>
        </div>
      </aside>

      <main className="content">
        {route.page === "home" && <Home overview={o} error={overview.error} />}
        {route.page === "todos" && <AllTodos apps={o?.apps ?? []} />}
        {route.page === "app" && <AppPage key={route.app} id={route.app} tab={route.tab} params={route.params} onRefreshed={() => void overview.reload()} />}
      </main>
    </div>
  );
}
