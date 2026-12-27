import type { HealthResult } from "../api";
import { Ago, Card, Empty, Status, type Tone } from "../components/ui";
import { shortDay } from "../format";

export function certTone(days: number | null): [Tone, string] {
  if (days === null) return ["neutral", "Not checked"];
  if (days < 7) return ["critical", `${days} days left`];
  if (days < 21) return ["warning", `${days} days left`];
  return ["good", `${days} days left`];
}

export function Health({ targets, intervalSec }: { targets: HealthResult[]; intervalSec: number }) {
  if (!targets.length) {
    return <Card><Empty>No health checks for this app. Add URLs under <code>health:</code> in <code>hub.yaml</code>.</Empty></Card>;
  }
  const up = targets.filter((t) => t.up).length;
  return (
    <div className="stack">
      <p className="ink-2 small" style={{ margin: 0 }}>
        {up} of {targets.length} up. Each URL is fetched every {Math.round(intervalSec / 60)} minutes with no credentials;
        "Reachable" targets count any answer below 500 as up.
      </p>
      <div className="grid cols-3">
        {targets.map((t) => {
          const [ctone, ctext] = certTone(t.cert_days_left);
          const label = t.up ? (t.expect === "ok" ? "Up" : "Reachable") : "Down";
          return (
            <Card key={t.url} title={t.name} right={<Status tone={t.up ? "good" : "critical"} label={label} />}>
              <table className="data compact">
                <tbody>
                  <tr><td className="ink-2">URL</td><td className="mono small break"><a href={t.url} target="_blank" rel="noreferrer">{t.url.replace(/^https?:\/\//, "")}</a></td></tr>
                  <tr><td className="ink-2">HTTP</td><td>{t.status_code ?? "—"}</td></tr>
                  <tr><td className="ink-2">Response</td><td>{t.latency_ms !== null ? <LatencyBar ms={t.latency_ms} /> : "—"}</td></tr>
                  <tr><td className="ink-2">TLS</td><td><Status tone={ctone} label={ctext} />{t.cert_expires && <span className="muted small"> · {shortDay(t.cert_expires)}</span>}</td></tr>
                  <tr><td className="ink-2">Server</td><td className="small">{t.server ?? "—"}</td></tr>
                  <tr><td className="ink-2">Checked</td><td className="small"><Ago iso={t.checked_at} /></td></tr>
                </tbody>
              </table>
              {t.error && <p className="note small">{t.error}</p>}
            </Card>
          );
        })}
      </div>
    </div>
  );
}

function LatencyBar({ ms }: { ms: number }) {
  const tone = ms < 400 ? "good" : ms < 1500 ? "warning" : "critical";
  return (
    <span className="latency">
      <span className="latency-track"><span className={`latency-fill tone-bg-${tone}`} style={{ width: `${Math.min(100, (ms / 2000) * 100)}%` }} /></span>
      <span>{ms} ms</span>
    </span>
  );
}
