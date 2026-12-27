import type { ActivityEvent, AppDetail, PullRequest } from "../api";
import { Ago, Card, CiStatus, Empty, Icon, LabelChip, Meter, RepoTag, Stat, type IconName } from "../components/ui";
import { compact, shortDay } from "../format";
import { appHref } from "../route";

export function AppOverview({ d, multi }: { d: AppDetail; multi: boolean }) {
  const s = d.summary;
  const openMilestones = d.milestones.filter((m) => m.state === "open");
  return (
    <div className="stack">
      <div className="stats">
        <Stat label="Needs you" value={s.needs_you} tone={s.needs_you ? "accent" : undefined} href={appHref(s.id, "needs")}
              sub={`labelled ${d.labels.needs_you.slice(0, 2).join(", ")}${d.labels.needs_you.length > 2 ? "…" : ""}`} />
        <Stat label="Open issues" value={`${compact(s.open_issues)}${s.issues_truncated ? "+" : ""}`}
              sub={s.issues_truncated ? "capped by max_issue_pages" : `${d.areas.length ? `top area: ${d.areas[0].name}` : "across all repos"}`} />
        <Stat label="Open PRs" value={`${s.open_prs}${s.prs_truncated ? "+" : ""}`} sub={`${d.open_prs.filter((p) => p.ci === "failing").length} with failing CI`} />
        <Stat label="CI" value={s.ci_state === "failing" ? "Failing" : s.ci_state === "passing" ? "Passing" : s.ci_state === "running" ? "Running" : "No CI"}
              tone={s.ci_state === "failing" ? "critical" : s.ci_state === "passing" ? "good" : undefined} sub="worst default branch" />
        <Stat label="Latest release" value={s.latest_release?.tag ?? "—"}
              sub={s.latest_release ? <Ago iso={s.latest_release.published_at} /> : "no releases"} />
      </div>

      <div className="grid cols-2">
        <Card title="Repos" flush>
          <table className="data">
            <thead><tr><th>Repo</th><th>CI</th><th className="num">Issues</th><th className="num">PRs</th><th>Release</th><th>Pushed</th></tr></thead>
            <tbody>
              {d.repos.map((r) => (
                <tr key={r.full_name}>
                  <td><a className="mono" href={r.url} target="_blank" rel="noreferrer">{r.full_name}</a>
                    <div className="muted small">{r.default_branch}{r.head && <> @ <a className="mono" href={r.head.url} target="_blank" rel="noreferrer">{r.head.sha.slice(0, 7)}</a></>}</div></td>
                  <td><CiStatus state={r.ci.state} url={r.ci.latest_finished?.url} /></td>
                  <td className="num">{r.open_issues}</td>
                  <td className="num">{r.open_prs}</td>
                  <td className="mono small">{r.latest_release ? <a href={r.latest_release.url} target="_blank" rel="noreferrer">{r.latest_release.tag}</a> : "—"}</td>
                  <td className="small ink-2"><Ago iso={r.pushed_at} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card title="Milestones" meta={openMilestones.length ? `${openMilestones.length} open` : undefined}>
          {openMilestones.length === 0 && <Empty>No open milestones.</Empty>}
          <ul className="milestones">
            {openMilestones.slice(0, 6).map((m) => (
              <li key={`${m.repo}#${m.number}`}>
                <div className="row between small">
                  <span><RepoTag repo={m.repo} show={multi} /><a href={m.url} target="_blank" rel="noreferrer">{m.title}</a></span>
                  <span className="ink-2">{m.closed}/{m.open + m.closed} closed · {Math.round(m.percent)}%{m.due_on && <> · due {shortDay(m.due_on)}</>}</span>
                </div>
                <Meter percent={m.percent} label={`${m.title}: ${m.percent}%`} />
              </li>
            ))}
          </ul>
        </Card>
      </div>

      {d.pipeline.length > 0 && (
        <Card title="Pipeline" meta="by label">
          <div className="pipeline">
            {d.pipeline.map((c) => (
              <div key={c.id} className="pipe-col">
                <div className="pipe-head"><span>{c.title}</span><b>{c.count}</b></div>
                <ul>{c.items.slice(0, 6).map((i) => (
                  <li key={`${i.repo}#${i.number}`}><a href={i.url} target="_blank" rel="noreferrer"><span className="muted">#{i.number}</span> {i.title}</a></li>
                ))}</ul>
              </div>
            ))}
          </div>
        </Card>
      )}

      <div className="grid cols-2">
        <Card title="Open pull requests" meta={`${d.open_prs.length}${s.prs_truncated ? "+" : ""} open, newest activity first`}>
          {d.open_prs.length === 0 && <Empty>No open pull requests.</Empty>}
          <ul className="list">{d.open_prs.slice(0, 10).map((p) => <PrRow key={`${p.repo}#${p.number}`} pr={p} multi={multi} />)}</ul>
        </Card>
        <Card title="Recent activity">
          <ul className="list">{d.activity.slice(0, 14).map((e, i) => <ActivityRow key={i} e={e} multi={multi} />)}</ul>
        </Card>
      </div>

      {d.areas.length > 0 && (
        <Card title="Open issues by label">
          <div className="bars">
            {d.areas.slice(0, 10).map((a) => (
              <div key={a.name} className="bar-row">
                <span className="bar-label"><LabelChip label={a} /></span>
                <span className="bar-track"><span className="bar-fill" style={{ width: `${(a.count / d.areas[0].count) * 100}%` }} /></span>
                <span className="bar-value">{a.count}</span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}

export function PrRow({ pr, multi }: { pr: PullRequest; multi: boolean }) {
  return (
    <li className="item">
      <div className="item-lead"><CiStatus state={pr.ci} url={pr.ci_url} /></div>
      <div className="item-main">
        <a className="item-title" href={pr.url} target="_blank" rel="noreferrer">
          <RepoTag repo={pr.repo} show={multi} /><span className="muted">#{pr.number}</span> {pr.title}
          {pr.draft && <span className="pill small-pill">Draft</span>}
        </a>
        <div className="item-sub">
          <span>{pr.author}</span><span>· <Ago iso={pr.updated_at} prefix="updated " /></span>
          {pr.labels.slice(0, 3).map((l) => <LabelChip key={l.name} label={l} />)}
        </div>
      </div>
    </li>
  );
}

const KIND: Record<ActivityEvent["kind"], [IconName, string]> = {
  pr_merged: ["pr", "Merged"],
  issue_closed: ["check", "Closed"],
  issue_not_planned: ["check", "Not planned"],
  issue_opened: ["issue", "Opened"],
  commit: ["commit", "Commit"],
};

function ActivityRow({ e, multi }: { e: ActivityEvent; multi: boolean }) {
  const [icon, verb] = KIND[e.kind];
  return (
    <li className="item">
      <div className={`item-icon kind-${e.kind}`}><Icon name={icon} size={14} /></div>
      <div className="item-main">
        <a className="item-title" href={e.url} target="_blank" rel="noreferrer">
          <RepoTag repo={e.repo} show={multi} />
          {e.number !== null ? <span className="muted">#{e.number} </span> : <span className="muted mono">{e.sha} </span>}
          {e.title}
        </a>
        <div className="item-sub">{verb} · <Ago iso={e.at} />{e.agent && <span className="pill small-pill agent-pill"><Icon name="bot" size={11} /> agent</span>}</div>
      </div>
    </li>
  );
}
