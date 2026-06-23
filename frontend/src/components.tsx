import type { MetricPoint } from "./api";

const FLAG_LABELS: Record<string, string> = {
  cadence_30: "30-day refresh",
  cadence_60: "60-day refresh",
  cadence_90: "90-day refresh",
  cadence_180: "180-day refresh",
  traffic_decay: "Traffic decay",
  ranking_decay: "Ranking decay",
};

export function FlagBadge({ type }: { type: string }) {
  const kind = type.startsWith("cadence") ? "cadence" : type.replace("_decay", "");
  return <span className={`badge badge-${kind}`}>{FLAG_LABELS[type] ?? type}</span>;
}

export function SeverityPill({ severity }: { severity: string }) {
  return <span className={`pill pill-${severity}`}>{severity}</span>;
}

export function StatusPill({ status }: { status: string }) {
  return <span className={`pill pill-status pill-${status}`}>{status.replace("_", " ")}</span>;
}

export function ScoreBar({ score }: { score: number }) {
  return (
    <div className="scorebar" title={`Priority ${score}`}>
      <div className="scorebar-fill" style={{ width: `${score}%` }} />
      <span className="scorebar-label">{score.toFixed(0)}</span>
    </div>
  );
}

export function Sparkline({ points, color = "#2563eb" }: { points: MetricPoint[]; color?: string }) {
  if (points.length < 2) return <span className="muted">no data</span>;
  const w = 220;
  const h = 44;
  const values = points.map((p) => p.value);
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const span = max - min || 1;
  const step = w / (points.length - 1);
  const path = points
    .map((p, i) => `${i === 0 ? "M" : "L"} ${(i * step).toFixed(1)} ${(h - ((p.value - min) / span) * h).toFixed(1)}`)
    .join(" ");
  return (
    <svg className="sparkline" width={w} height={h} viewBox={`0 0 ${w} ${h}`}>
      <path d={path} fill="none" stroke={color} strokeWidth={2} />
    </svg>
  );
}

export function Evidence({ data }: { data: Record<string, unknown> }) {
  return <pre className="evidence">{JSON.stringify(data, null, 2)}</pre>;
}
