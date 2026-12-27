import { useCallback, useEffect, useState, type FormEvent } from "react";
import { getJson, todosApi, type Todo } from "../api";
import { orderAfterMove, splitTodos } from "../todos";
import { Ago, Card, Icon, Status } from "./ui";

/** A to-do list for one scope ("global" or an app id). Stored in devhub's local
 * SQLite file only; nothing here is sent to GitHub. */
export function TodoList({ scope, title, linkHint, compact }: {
  scope: string; title?: string; linkHint: string; compact?: boolean;
}) {
  const [todos, setTodos] = useState<Todo[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showDone, setShowDone] = useState(false);
  const [dragId, setDragId] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      setTodos((await getJson<{ todos: Todo[] }>(`/api/todos?scope=${encodeURIComponent(scope)}`)).todos);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [scope]);

  useEffect(() => { void load(); }, [load]);

  const run = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
    await load();
  };

  const move = (id: number, toIndex: number) => {
    if (!todos) return;
    const ids = orderAfterMove(todos, id, toIndex);
    // Show the new order straight away; the server's answer replaces it.
    setTodos(ids.map((i, pos) => ({ ...todos.find((t) => t.id === i)!, position: pos })));
    void run(() => todosApi.reorder(scope, ids));
  };

  const { open, done } = splitTodos(todos ?? []);

  return (
    <Card title={title ?? "To-dos"} meta={todos ? `${open.length} open` : undefined} className="todo-card"
          right={done.length > 0 && (
            <button type="button" className="link-btn" onClick={() => setShowDone(!showDone)}>
              {showDone ? "Hide" : "Show"} completed ({done.length})
            </button>
          )}>
      <AddTodo linkHint={linkHint} onAdd={(t, l) => run(() => todosApi.add(scope, t, l))} />
      {error && <p className="form-error" role="alert">{error}</p>}
      {todos === null && !error && <p className="empty">Loading…</p>}
      {todos && open.length === 0 && <p className="empty">{compact ? "Nothing here yet." : "Nothing to do. Add something above, or send an item here from a Needs-you queue."}</p>}
      <ol className="todos">
        {open.map((t, i) => (
          <li key={t.id} className={`todo${dragId === t.id ? " dragging" : ""}`} draggable
              onDragStart={(e) => { setDragId(t.id); e.dataTransfer.effectAllowed = "move"; }}
              onDragEnd={() => setDragId(null)}
              onDragOver={(e) => { if (dragId !== null) e.preventDefault(); }}
              onDrop={(e) => { e.preventDefault(); if (dragId !== null && dragId !== t.id) move(dragId, i); setDragId(null); }}>
            <span className="grip" aria-hidden="true"><Icon name="grip" size={14} /></span>
            <TodoRow todo={t} onToggle={() => run(() => todosApi.update(t.id, { done: true }))}
                     onRename={(title) => run(() => todosApi.update(t.id, { title }))}
                     onDelete={() => run(() => todosApi.remove(t.id))} />
            <span className="todo-move">
              <button type="button" className="icon-only" aria-label={`Move "${t.title}" up`} disabled={i === 0} onClick={() => move(t.id, i - 1)}><Icon name="up" size={14} /></button>
              <button type="button" className="icon-only" aria-label={`Move "${t.title}" down`} disabled={i === open.length - 1} onClick={() => move(t.id, i + 1)}><Icon name="down" size={14} /></button>
            </span>
          </li>
        ))}
      </ol>
      {showDone && done.length > 0 && (
        <ol className="todos done-list">
          {done.map((t) => (
            <li key={t.id} className="todo done">
              <TodoRow todo={t} onToggle={() => run(() => todosApi.update(t.id, { done: false }))}
                       onRename={(title) => run(() => todosApi.update(t.id, { title }))}
                       onDelete={() => run(() => todosApi.remove(t.id))} />
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}

function AddTodo({ linkHint, onAdd }: { linkHint: string; onAdd: (title: string, link: string) => Promise<void> }) {
  const [title, setTitle] = useState("");
  const [link, setLink] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setBusy(true);
    await onAdd(title, link);
    setBusy(false);
    setTitle("");
    setLink("");
  };
  return (
    <form className="todo-add" onSubmit={submit}>
      <input aria-label="New to-do" placeholder="Add a to-do…" value={title} maxLength={300} onChange={(e) => setTitle(e.target.value)} />
      <input aria-label="Link to an issue (optional)" className="todo-link-input" placeholder={linkHint} value={link} onChange={(e) => setLink(e.target.value)} />
      <button type="submit" className="btn primary" disabled={busy || !title.trim()}><Icon name="plus" size={14} />Add</button>
    </form>
  );
}

function TodoRow({ todo, onToggle, onRename, onDelete }: {
  todo: Todo; onToggle: () => void; onRename: (title: string) => void; onDelete: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(todo.title);
  const link = todo.link;
  const finish = (save: boolean) => {
    setEditing(false);
    if (save && draft.trim() && draft.trim() !== todo.title) onRename(draft.trim());
    else setDraft(todo.title);
  };
  return (
    <>
      <input type="checkbox" className="todo-check" checked={todo.done} onChange={onToggle}
             aria-label={todo.done ? `Mark "${todo.title}" not done` : `Mark "${todo.title}" done`} />
      <div className="todo-main">
        {editing ? (
          <input className="todo-edit" autoFocus value={draft} maxLength={300} aria-label="Edit to-do"
                 onChange={(e) => setDraft(e.target.value)} onBlur={() => finish(true)}
                 onKeyDown={(e) => { if (e.key === "Enter") finish(true); if (e.key === "Escape") finish(false); }} />
        ) : (
          <button type="button" className="todo-title" title="Click to edit" onClick={() => setEditing(true)}>{todo.title}</button>
        )}
        <div className="todo-sub">
          {link && (
            <a href={link.url} target="_blank" rel="noreferrer" className="todo-link">
              <Icon name="link" size={12} /> {link.repo}#{link.number}
              {link.title && <span className="ink-2"> · {link.title}</span>}
            </a>
          )}
          {link?.state && (
            <Status tone={link.state === "open" ? "accent" : link.merged ? "good" : "neutral"}
                    label={link.state === "open" ? "Open" : link.merged ? "Merged" : "Closed"} />
          )}
          {todo.done ? <Ago iso={todo.done_at} prefix="done " /> : <Ago iso={todo.created_at} prefix="added " />}
        </div>
      </div>
      <button type="button" className="icon-only danger" aria-label={`Delete "${todo.title}"`} onClick={onDelete}><Icon name="trash" size={14} /></button>
    </>
  );
}
