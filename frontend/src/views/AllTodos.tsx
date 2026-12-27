import type { AppSummary } from "../api";
import { TodoList } from "../components/TodoList";

export function AllTodos({ apps }: { apps: AppSummary[] }) {
  return (
    <>
      <header className="page-head">
        <div>
          <h1>My to-dos</h1>
          <p className="ink-2">Your own list, kept in devhub's local database. Nothing here is sent to GitHub.</p>
        </div>
      </header>
      <div className="todo-layout">
        <TodoList scope="global" title="Everything" linkHint="owner/repo#123 (optional)" />
        <div className="stack">
          {apps.map((a) => (
            <TodoList key={a.id} scope={a.id} title={a.name} compact linkHint={`#123 or ${a.repos[0]}#123`} />
          ))}
        </div>
      </div>
    </>
  );
}
