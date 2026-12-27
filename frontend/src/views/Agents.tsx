import type { AgentReason, AppDetail } from "../api";
import { Ago, Card, Empty, Icon, RepoTag, Stat } from "../components/ui";
import { PrRow } from "./AppOverview";

const REASON: Record<AgentReason, string> = {
  author: "agent author",
  label: "agent label",
  marker: "agent marker in text",
};

export function Agents({ d, multi }: { d: AppDetail; multi: boolean }) {
  const a = d.agents;
  return (
    <div className="stack">
      <p className="ink-2 small" style={{ margin: 0 }}>
        PRs and commits by bot or AI-agent accounts, PRs labelled {d.labels.agent.length ? d.labels.agent.map((l, i) => <span key={l}>{i > 0 && ", "}<code>{l}</code></span>) : "(no agent labels set)"},
        and anything whose message or description carries an agent marker such as a <code>Co-Authored-By: Claude</code> trailer.
      </p>
      <div className="stats">
        <Stat label="Open agent PRs" value={a.open_prs.length} sub={`${a.open_prs.filter((p) => p.ci === "failing").length} failing CI`} />
        <Stat label="Merged in 7 days" value={a.merged_7d} sub={`${a.merged_prs.length} in the recent window`} />
        <Stat label="Merge rate" value={a.merge_rate === null ? "—" : `${a.merge_rate}%`} sub={`of recently closed agent PRs (${a.closed_unmerged} closed unmerged)`} />
        <Stat label="Agent commits" value={a.commits.length} sub="in the last 30 on each default branch" />
      </div>

      <div className="grid cols-2-1">
        <Card title="Open agent PRs" meta={`${a.open_prs.length}`}>
          {a.open_prs.length === 0 && <Empty>No open PRs from agents.</Empty>}
          <ul className="list">{a.open_prs.map((p) => <PrRow key={`${p.repo}#${p.number}`} pr={p} multi={multi} />)}</ul>
        </Card>
        <Card title="By author" flush>
          {a.by_author.length === 0 ? <Empty>No agent activity in the recent window.</Empty> : (
            <table className="data">
              <thead><tr><th>Author</th><th className="num">Open</th><th className="num">Merged</th></tr></thead>
              <tbody>{a.by_author.map((r) => (
                <tr key={r.author}><td className="mono small"><Icon name="bot" size={13} /> {r.author}</td><td className="num">{r.open}</td><td className="num">{r.merged}</td></tr>
              ))}</tbody>
            </table>
          )}
        </Card>
      </div>

      <div className="grid cols-2">
        <Card title="Recently merged agent PRs">
          {a.merged_prs.length === 0 && <Empty>None in the recent window.</Empty>}
          <ul className="list">{a.merged_prs.slice(0, 12).map((p) => (
            <li key={`${p.repo}#${p.number}`} className="item">
              <div className="item-icon kind-pr_merged"><Icon name="pr" size={14} /></div>
              <div className="item-main">
                <a className="item-title" href={p.url} target="_blank" rel="noreferrer"><RepoTag repo={p.repo} show={multi} /><span className="muted">#{p.number}</span> {p.title}</a>
                <div className="item-sub"><span className="mono">{p.author}</span> · <Ago iso={p.merged_at} prefix="merged " />{p.agent_reason && <> · {REASON[p.agent_reason]}</>}</div>
              </div>
            </li>
          ))}</ul>
        </Card>
        <Card title="Agent commits on default branches">
          {a.commits.length === 0 && <Empty>No agent-marked commits in the latest 30 per repo.</Empty>}
          <ul className="list">{a.commits.slice(0, 12).map((c) => (
            <li key={c.sha} className="item">
              <div className="item-icon kind-commit"><Icon name="commit" size={14} /></div>
              <div className="item-main">
                <a className="item-title" href={c.url} target="_blank" rel="noreferrer"><RepoTag repo={c.repo} show={multi} /><span className="muted mono">{c.sha.slice(0, 7)}</span> {c.message}</a>
                <div className="item-sub"><span className="mono">{c.author}</span> · <Ago iso={c.date} />{c.agent_reason && <> · {REASON[c.agent_reason]}</>}</div>
              </div>
            </li>
          ))}</ul>
        </Card>
      </div>
    </div>
  );
}
