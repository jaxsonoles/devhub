import type { Todo } from "./api";

/** Open items in list order, then done items newest-first. */
export function splitTodos(todos: Todo[]): { open: Todo[]; done: Todo[] } {
  const open = todos.filter((t) => !t.done).sort((a, b) => a.position - b.position || a.id - b.id);
  const done = todos.filter((t) => t.done).sort((a, b) => (b.done_at ?? "").localeCompare(a.done_at ?? ""));
  return { open, done };
}

/** Move `id` to `toIndex` within `ids`; returns a new array (unchanged if `id` is missing). */
export function moveId(ids: number[], id: number, toIndex: number): number[] {
  const from = ids.indexOf(id);
  if (from < 0) return ids;
  const next = ids.filter((x) => x !== id);
  next.splice(Math.max(0, Math.min(toIndex, next.length)), 0, id);
  return next;
}

/** The full order to send after reordering the open items: open first, then done. */
export function orderAfterMove(todos: Todo[], id: number, toIndex: number): number[] {
  const { open, done } = splitTodos(todos);
  return [...moveId(open.map((t) => t.id), id, toIndex), ...done.map((t) => t.id)];
}
