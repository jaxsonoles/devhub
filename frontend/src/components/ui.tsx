import type { ReactNode } from "react";
import type { CiState, Label } from "../api";
import { labelInk, priorityLabel, timeAgo } from "../format";

export type Tone = "good" | "warning" | "critical" | "neutral" | "running" | "accent";

const GLYPH: Record<Tone, string> = { good: "✓", warning: "!", critical: "✕", neutral: "–", running: "●", accent: "●" };

/** A status is never colour alone: glyph + colour + text. */
export function Status({ tone, label, title }: { tone: Tone; label: ReactNode; title?: string }) {
  return (
    <span className={`status status-${tone}`} title={title}>
      <span className="status-glyph" aria-hidden="true">{GLYPH[tone]}</span>
      <span>{label}</span>
    </span>
  );
}

export const CI_TONE: Record<CiState, [Tone, string]> = {
  passing: ["good", "Passing"],
  failing: ["critical", "Failing"],
  running: ["running", "Running"],
  cancelled: ["neutral", "Cancelled"],
  none: ["neutral", "No recent CI"],
};

export function CiStatus({ state, url }: { state: CiState; url?: string | null }) {
  const [tone, label] = CI_TONE[state];
  const badge = <Status tone={tone} label={label} />;
  return url ? <a className="plain" href={url} target="_blank" rel="noreferrer">{badge}</a> : badge;
}

// Stroke-only icons (lucide shapes, ISC), inlined so nothing is fetched.
const PATHS = {
  grid: <><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></>,
  check: <><circle cx="12" cy="12" r="10" /><path d="m9 12 2 2 4-4" /></>,
  inbox: <><path d="M22 12h-6l-2 3h-4l-2-3H2" /><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" /></>,
  bot: <><path d="M12 8V4H8" /><rect width="16" height="12" x="4" y="8" rx="2" /><path d="M2 14h2M20 14h2M15 13v2M9 13v2" /></>,
  pulse: <path d="M22 12h-4l-3 9L9 3l-3 9H2" />,
  book: <><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z" /><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z" /></>,
  home: <><path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /><path d="M9 22V12h6v10" /></>,
  pr: <><circle cx="18" cy="18" r="3" /><circle cx="6" cy="6" r="3" /><path d="M13 6h3a2 2 0 0 1 2 2v7" /><path d="M6 9v12" /></>,
  issue: <><circle cx="12" cy="12" r="10" /><circle cx="12" cy="12" r="1" /></>,
  tag: <><path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z" /><circle cx="7.5" cy="7.5" r=".5" /></>,
  refresh: <><path d="M21 12a9 9 0 1 1-3-6.7L21 8" /><path d="M21 3v5h-5" /></>,
  moon: <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />,
  out: <><path d="M7 7h10v10" /><path d="M7 17 17 7" /></>,
  trash: <><path d="M3 6h18" /><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6" /><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" /></>,
  up: <path d="m18 15-6-6-6 6" />,
  down: <path d="m6 9 6 6 6-6" />,
  grip: <><circle cx="9" cy="6" r="1" /><circle cx="15" cy="6" r="1" /><circle cx="9" cy="12" r="1" /><circle cx="15" cy="12" r="1" /><circle cx="9" cy="18" r="1" /><circle cx="15" cy="18" r="1" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
  link: <><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" /><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" /></>,
  commit: <><circle cx="12" cy="12" r="3" /><path d="M3 12h6M15 12h6" /></>,
  flag: <><path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z" /><path d="M4 22v-7" /></>,
  menu: <path d="M4 6h16M4 12h16M4 18h16" />,
} as const;
export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 16 }: { name: IconName; size?: number }) {
  return <svg className="ic" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">{PATHS[name]}</svg>;
}

export function Logo() {
  return (
    <svg width="22" height="22" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="var(--accent)" />
      <path d="M9 10h6v6H9zM17 10h6v6h-6zM9 18h6v6H9z" fill="#fff" />
      <path d="M17 18h6v6h-6z" fill="#fff" opacity=".45" />
    </svg>
  );
}

export function Card({ title, meta, right, children, className, flush }: {
  title?: ReactNode; meta?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; flush?: boolean;
}) {
  return (
    <section className={`card${flush ? " flush" : ""}${className ? ` ${className}` : ""}`}>
      {(title || meta || right) && (
        <header className="card-head">
          {title && <h2>{title}</h2>}
          {meta && <span className="meta">{meta}</span>}
          {right && <span className="right">{right}</span>}
        </header>
      )}
      {children}
    </section>
  );
}

export function Stat({ label, value, sub, tone, href }: {
  label: string; value: ReactNode; sub?: ReactNode; tone?: Tone; href?: string;
}) {
  const body = (
    <>
      <span className="stat-label">{label}</span>
      <span className={`stat-value${tone ? ` tone-${tone}` : ""}`}>{value}</span>
      {sub && <span className="stat-sub">{sub}</span>}
    </>
  );
  return href ? <a className="stat" href={href}>{body}</a> : <div className="stat">{body}</div>;
}

export function Meter({ percent, label }: { percent: number; label: string }) {
  const clamped = Math.max(0, Math.min(100, percent));
  return (
    <div className="meter" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={clamped} aria-label={label}>
      <div style={{ width: `${clamped}%` }} />
    </div>
  );
}

export function LabelChip({ label }: { label: Label }) {
  const bg = label.color ? `#${label.color}` : undefined;
  return (
    <span className="label" style={bg ? { background: bg, color: labelInk(label.color), borderColor: "transparent" } : undefined}>
      {label.name}
    </span>
  );
}

export function PriorityChip({ rank }: { rank: number | null | undefined }) {
  const text = priorityLabel(rank);
  if (!text) return null;
  return <span className={`prio prio-${Math.min(rank!, 3)}`} title="Priority">{text}</span>;
}

export function Ago({ iso, prefix }: { iso: string | null | undefined; prefix?: string }) {
  return (
    <time dateTime={iso ?? undefined} title={iso ? new Date(iso).toLocaleString() : undefined}>
      {prefix}{timeAgo(iso)}
    </time>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}

export function RepoTag({ repo, show = true }: { repo: string; show?: boolean }) {
  return show ? <span className="repo-tag mono">{repo.split("/")[1] ?? repo}</span> : null;
}

export function SyncErrors({ sync }: { sync: { repos: { repo: string; error: string | null; error_at: string | null }[]; health: { error: string | null } | null } }) {
  const failed = sync.repos.filter((r) => r.error);
  if (!failed.length && !sync.health?.error) return null;
  return (
    <div className="banner" role="status">
      {failed.map((r) => (
        <div key={r.repo}>
          <Status tone="critical" label={`${r.repo}: refresh failed`} /> <span className="ink-2 small">{r.error}</span>{" "}
          <span className="muted small">(<Ago iso={r.error_at} />; showing the last good data)</span>
        </div>
      ))}
      {sync.health?.error && <div><Status tone="critical" label="Health checks failed" /> <span className="ink-2 small">{sync.health.error}</span></div>}
    </div>
  );
}
