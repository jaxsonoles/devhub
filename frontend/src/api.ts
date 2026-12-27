// Shapes returned by the backend. They mirror backend/devhub/collect.py and apps.py.

import { useCallback, useEffect, useRef, useState } from "react";

export interface Label { name: string; color: string }
export type CiState = "passing" | "failing" | "running" | "cancelled" | "none";

export interface Issue {
  repo: string; number: number; title: string; url: string; state: string; labels: Label[];
  milestone: string | null; author: string | null; assignees: string[]; comments: number;
  created_at: string; updated_at: string; closed_at: string | null; body: string;
  blocked_by: number; blocking: number; due: string | null;
}

export interface PullRequest {
  repo: string; number: number; title: string; url: string; state: string; draft: boolean;
  merged_at: string | null; closed_at: string | null; created_at: string; updated_at: string;
  author: string | null; head: string; base: string; labels: Label[]; body: string;
  ci: CiState; ci_url: string | null; agent_reason?: AgentReason;
}

export type AgentReason = "author" | "label" | "marker";

export interface NeedsYouItem extends Issue {
  kind: "issue" | "pr"; priority: number | null; ci?: CiState; draft?: boolean;
}

export interface Run {
  id: number; repo?: string; name: string; title: string; branch: string; sha: string; event: string;
  status: string; conclusion: string | null; url: string; created_at: string; actor: string | null;
}

export interface Milestone {
  repo: string; number: number; title: string; description: string; state: string;
  open: number; closed: number; percent: number; due_on: string | null; url: string;
}

export interface Release {
  repo: string; tag: string; name: string | null; url: string; published_at: string | null; prerelease: boolean;
}

export interface Commit {
  repo: string; sha: string; message: string; body: string; author: string; date: string; url: string;
  agent_reason?: AgentReason;
}

export interface HealthResult {
  name: string; url: string; expect: "ok" | "reachable"; checked_at: string; status_code: number | null;
  latency_ms: number | null; server: string | null; up: boolean; error: string | null;
  cert_expires: string | null; cert_days_left: number | null;
}

export interface Sync {
  repos: { repo: string; fetched_at: string | null; error: string | null; error_at: string | null }[];
  health: { fetched_at: string | null; error: string | null; error_at: string | null } | null;
}

export interface AppSummary {
  id: string; name: string; description: string; url: string | null; repos: string[]; synced_repos: number;
  open_issues: number; issues_truncated: boolean; open_prs: number; prs_truncated: boolean; needs_you: number;
  agent_open_prs: number; agent_merged_7d: number;
  ci: { repo: string; branch: string; state: CiState; url: string | null }[]; ci_state: CiState;
  latest_release: Release | null; milestone: Milestone | null;
  health: { total: number; up: number; cert_min_days: number | null };
  last_push: string | null; sync: Sync;
}

export interface Meta {
  title: string; version: string; server_time: string; poll_seconds: number; health_poll_seconds: number;
  rate_remaining: number | null; token_configured: boolean; token_source: string;
}

export interface HubInfo {
  meta: Meta;
  apps: { id: string; name: string; description: string; url: string | null; repos: string[]; has_health: boolean; has_docs: boolean }[];
}

export interface Overview { meta: Meta; apps: AppSummary[] }

export interface ActivityEvent {
  kind: "issue_closed" | "issue_not_planned" | "issue_opened" | "pr_merged" | "commit";
  at: string; repo: string; number: number | null; title: string; url: string; sha?: string; agent?: boolean;
}

export interface RepoStatus {
  full_name: string; url: string; description: string; private: boolean; archived: boolean; default_branch: string;
  pushed_at: string | null; stars: number;
  ci: { latest: Run | null; latest_finished: Run | null; state: CiState; running: boolean };
  head: Commit | null; latest_release: Release | null; open_issues: number; open_prs: number;
}

export interface AgentActivity {
  open_prs: PullRequest[]; merged_prs: PullRequest[]; closed_unmerged: number; commits: Commit[];
  merged_7d: number; merge_rate: number | null; by_author: { author: string; open: number; merged: number }[];
}

export interface AppDetail {
  meta: Meta;
  summary: AppSummary & { sync?: Sync };
  labels: { needs_you: string[]; agent: string[]; pipeline: { label: string; title: string }[] };
  repos: RepoStatus[];
  needs_you: NeedsYouItem[];
  agents: AgentActivity;
  open_prs: PullRequest[];
  open_issues: Issue[];
  milestones: Milestone[];
  releases: Release[];
  runs: Run[];
  pipeline: { id: string; title: string; count: number; items: { repo: string; number: number; title: string; url: string }[] }[];
  areas: { name: string; color: string; count: number }[];
  activity: ActivityEvent[];
  health: HealthResult[];
  sync: Sync;
}

export interface Todo {
  id: number; scope: string; title: string; done: boolean; position: number;
  link: { repo: string; number: number; url: string; title?: string; state?: string; kind?: string; merged?: boolean } | null;
  created_at: string; done_at: string | null;
}

export class ApiError extends Error {}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init);
  if (!resp.ok) {
    let detail = "";
    try {
      const body = await resp.json();
      detail = typeof body.detail === "string" ? body.detail : Array.isArray(body.detail) ? body.detail.map((d: { msg: string }) => d.msg).join("; ") : "";
    } catch { /* not JSON */ }
    throw new ApiError(detail || `${resp.status} ${resp.statusText}`.trim());
  }
  return (resp.status === 204 ? null : await resp.json()) as T;
}

export const getJson = <T,>(url: string) => request<T>(url);

/** Writes go only to the local to-do list. The header proves the request came from this page. */
function write<T>(method: string, url: string, body?: unknown): Promise<T> {
  return request<T>(url, {
    method,
    headers: { "Content-Type": "application/json", "X-Devhub": "1" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export const todosApi = {
  add: (scope: string, title: string, link?: string) => write<Todo>("POST", "/api/todos", { scope, title, link: link || null }),
  update: (id: number, patch: { title?: string; done?: boolean; link?: string }) => write<Todo>("PATCH", `/api/todos/${id}`, patch),
  remove: (id: number) => write<null>("DELETE", `/api/todos/${id}`),
  reorder: (scope: string, ids: number[]) => write<{ todos: Todo[] }>("POST", "/api/todos/reorder", { scope, ids }),
};

/** Fetch `url`, then again every `everyMs` and whenever the tab comes back into view.
 * `reload(true)` adds ?refresh=1 so the server polls GitHub before answering. */
export function usePolling<T>(url: string | null, everyMs: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const inFlight = useRef(false);

  const load = useCallback(async (fresh = false) => {
    if (!url || (fresh && inFlight.current)) return;
    if (fresh) { inFlight.current = true; setRefreshing(true); }
    try {
      const sep = url.includes("?") ? "&" : "?";
      setData(await getJson<T>(fresh ? `${url}${sep}refresh=1` : url));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (fresh) { inFlight.current = false; setRefreshing(false); }
    }
  }, [url]);

  useEffect(() => {
    setData(null);
    void load();
    if (!everyMs) return;
    const timer = window.setInterval(() => void load(), everyMs);
    const onBack = () => { if (document.visibilityState === "visible") void load(); };
    document.addEventListener("visibilitychange", onBack);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onBack);
    };
  }, [load, everyMs]);

  return { data, error, refreshing, reload: load };
}
