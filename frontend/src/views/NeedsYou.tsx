import { useState } from "react";
import { todosApi, type AppDetail, type NeedsYouItem } from "../api";
import { Ago, Card, CiStatus, Empty, Icon, LabelChip, PriorityChip, RepoTag } from "../components/ui";
import { age } from "../format";
import { appHref } from "../route";

export function NeedsYou({ d, multi }: { d: AppDetail; multi: boolean }) {
  const items = d.needs_you;
  const [filter, setFilter] = useState<"all" | "issue" | "pr">("all");
  const rest = items.slice(1);
  const shown = rest.filter((i) => filter === "all" || i.kind === filter);
  const due = items.filter((i) => i.due).sort((a, b) => a.due!.localeCompare(b.due!));
  const top = items[0];
  return (
    <div className="stack">
      <p className="ink-2 small" style={{ margin: 0 }}>
        Open issues and PRs labelled {d.labels.needs_you.map((l, i) => <span key={l}>{i > 0 && ", "}<code>{l}</code></span>)}.
        Most urgent first (priority label or a <code>Priority: P1</code> line), then what unblocks the most, then oldest.
      </p>
      {items.length === 0 && <Card><Empty>Nothing is waiting on you. Labels are configured in <code>hub.yaml</code> under <code>labels.needs_you</code>.</Empty></Card>}
      {top && (
        <Card className="start-here" title="Start here">
          <QueueItem item={top} multi={multi} appId={d.summary.id} large />
        </Card>
      )}
      {due.length > 0 && (
        <Card title="Coming due">
          <ul className="list">{due.map((i) => (
            <li key={`${i.repo}#${i.number}`} className="item">
              <div className="item-lead mono small">{i.due}</div>
              <div className="item-main"><a className="item-title" href={i.url} target="_blank" rel="noreferrer">{i.title}</a></div>
            </li>
          ))}</ul>
        </Card>
      )}
      {items.length > 1 && (
        <Card title="Up next" meta={`${rest.length} more waiting`}
              right={
                <div className="seg" role="group" aria-label="Filter">
                  {(["all", "issue", "pr"] as const).map((f) => (
                    <button key={f} type="button" aria-pressed={filter === f} onClick={() => setFilter(f)}>
                      {f === "all" ? "All" : f === "issue" ? "Issues" : "PRs"}
                    </button>
                  ))}
                </div>
              }>
          <ul className="list">{shown.map((i) => <QueueItem key={`${i.repo}#${i.number}`} item={i} multi={multi} appId={d.summary.id} />)}</ul>
        </Card>
      )}
    </div>
  );
}

function QueueItem({ item, multi, appId, large }: { item: NeedsYouItem; multi: boolean; appId: string; large?: boolean }) {
  const [sent, setSent] = useState<"idle" | "busy" | "done" | "error">("idle");
  const addTodo = async () => {
    setSent("busy");
    try {
      await todosApi.add(appId, item.title, `${item.repo}#${item.number}`);
      setSent("done");
    } catch {
      setSent("error");
    }
  };
  const Wrapper = large ? "div" : "li";
  return (
    <Wrapper className={`item${large ? " item-large" : ""}`}>
      <div className="item-lead">
        <PriorityChip rank={item.priority} />
        {item.kind === "pr" ? <Icon name="pr" size={15} /> : <Icon name="issue" size={15} />}
      </div>
      <div className="item-main">
        <a className="item-title" href={item.url} target="_blank" rel="noreferrer">
          <RepoTag repo={item.repo} show={multi} /><span className="muted">#{item.number}</span> {item.title}
        </a>
        <div className="item-sub">
          <span title={new Date(item.created_at).toLocaleString()}>{age(item.created_at)} old</span>
          <span>· <Ago iso={item.updated_at} prefix="updated " /></span>
          {item.blocking > 0 && <span className="warn-text">· unblocks {item.blocking}</span>}
          {item.kind === "pr" && item.ci && <CiStatus state={item.ci} />}
          {item.labels.slice(0, 4).map((l) => <LabelChip key={l.name} label={l} />)}
        </div>
      </div>
      <div className="item-actions">
        {sent === "done"
          ? <a className="btn subtle" href={appHref(appId, "todos")}><Icon name="check" size={14} />In to-dos</a>
          : <button type="button" className="btn subtle" disabled={sent === "busy"} onClick={addTodo}
                    title="Add to this app's local to-do list (stays on this machine)">
              <Icon name="plus" size={14} />{sent === "error" ? "Retry" : "To-do"}
            </button>}
      </div>
    </Wrapper>
  );
}
