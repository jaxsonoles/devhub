import { usePolling } from "../api";
import { Markdown } from "../components/Markdown";
import { Card, Empty, Icon } from "../components/ui";
import { appHref } from "../route";

interface DocList { docs: { repo: string; path: string; size: number }[]; configured: string[]; loaded: boolean }
interface DocFile { repo: string; path: string; sha: string; size: number; binary: boolean; text: string | null; url: string }

export function Docs({ appId, params }: { appId: string; params: URLSearchParams }) {
  const list = usePolling<DocList>(`/api/apps/${encodeURIComponent(appId)}/docs`, 60_000);
  if (list.error) return <Empty>Couldn't list docs: {list.error}</Empty>;
  if (!list.data) return <Empty>Loading…</Empty>;
  const { docs, configured, loaded } = list.data;
  if (!configured.length) return <Card><Empty>No docs configured. Add paths or globs under <code>docs:</code> in <code>hub.yaml</code>.</Empty></Card>;
  if (!docs.length) return <Card><Empty>{loaded ? `None of ${configured.join(", ")} exist at the default branch's head.` : "Waiting for the first file-list sync…"}</Empty></Card>;
  const multi = new Set(docs.map((d) => d.repo)).size > 1;
  const repo = params.get("repo") ?? docs[0].repo;
  const path = params.get("path") ?? docs[0].path;
  const known = new Set(docs.map((d) => `${d.repo}:${d.path}`));
  return (
    <div className="browser">
      <nav className="card side" aria-label="Docs">
        {docs.map((d) => (
          <a key={`${d.repo}:${d.path}`} className="side-link" href={appHref(appId, "docs", { repo: d.repo, path: d.path })}
             aria-current={d.repo === repo && d.path === path ? "page" : undefined} title={`${d.repo}/${d.path}`}>
            {multi && <span className="muted">{d.repo.split("/")[1]}/</span>}{d.path}
          </a>
        ))}
      </nav>
      <DocView appId={appId} repo={repo} path={path}
               docHref={(p) => known.has(`${repo}:${p}`) ? appHref(appId, "docs", { repo, path: p }) : null} />
    </div>
  );
}

function DocView({ appId, repo, path, docHref }: { appId: string; repo: string; path: string; docHref: (p: string) => string | null }) {
  const url = `/api/apps/${encodeURIComponent(appId)}/doc?repo=${encodeURIComponent(repo)}&path=${encodeURIComponent(path)}`;
  const file = usePolling<DocFile>(url, 0);
  if (file.error) return <Card><Empty>Couldn't load {path}: {file.error}</Empty></Card>;
  if (!file.data || file.data.path !== path || file.data.repo !== repo) return <Card><Empty>Loading {path}…</Empty></Card>;
  const f = file.data;
  const isMd = /\.(md|markdown|mdx)$/i.test(f.path);
  return (
    <Card className="doc" title={<span className="mono">{f.path}</span>} meta={`${repo} · ${(f.size / 1024).toFixed(1)} KB at ${f.sha.slice(0, 7)}`}
          right={<a className="small" href={f.url} target="_blank" rel="noreferrer">GitHub <Icon name="out" size={12} /></a>}>
      {f.binary ? <Empty>Binary file. Open it on GitHub to view.</Empty>
        : isMd ? <Markdown text={f.text ?? ""} repo={repo} fromPath={f.path} docHref={docHref} />
        : <pre className="plain-text">{f.text}</pre>}
    </Card>
  );
}
