import type { DayCount } from "../api/types";

const CHART_WIDTH = 640;
const CHART_HEIGHT = 220;
const PAD = { left: 30, right: 12, top: 14, bottom: 26 };
const PLOT_WIDTH = CHART_WIDTH - PAD.left - PAD.right;
const PLOT_HEIGHT = CHART_HEIGHT - PAD.top - PAD.bottom;

function niceMax(value: number): number {
  return Math.max(4, Math.ceil(value / 4) * 4);
}

function dayLabel(day: string): string {
  return new Date(`${day}T00:00:00`).toLocaleDateString("en-AU", { day: "numeric", month: "short" });
}

export function DailyBars({ days, target }: { days: DayCount[]; target: number }) {
  const total = (entry: DayCount) => entry.count + (entry.imported ?? 0);
  const top = niceMax(Math.max(target, ...days.map(total)));
  const slot = PLOT_WIDTH / Math.max(days.length, 1);
  const y = (value: number) => PAD.top + PLOT_HEIGHT - (value / top) * PLOT_HEIGHT;
  const description = `Applications per day, last ${days.length} days, target ${target}`;

  return (
    <svg className="chart" viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`} role="img" aria-label={description}>
      {[0, top / 2, top].map((tick) => (
        <g key={tick}>
          <line x1={PAD.left} x2={CHART_WIDTH - PAD.right} y1={y(tick)} y2={y(tick)} stroke="var(--border)" />
          <text x={PAD.left - 6} y={y(tick) + 4} textAnchor="end">{tick}</text>
        </g>
      ))}
      {days.map((entry, index) => {
        const isToday = index === days.length - 1;
        const height = (entry.count / top) * PLOT_HEIGHT;
        const importedHeight = ((entry.imported ?? 0) / top) * PLOT_HEIGHT;
        const x = PAD.left + index * slot + slot * 0.18;
        const baseline = PAD.top + PLOT_HEIGHT;
        return (
          <g key={entry.day}>
            {importedHeight > 0 && (
              <rect className="imported-bar" x={x} y={baseline - height - importedHeight} width={slot * 0.64}
                height={importedHeight} rx={3} fill="none" stroke="var(--cream-muted)" strokeDasharray="3 3" strokeOpacity={0.6}>
                <title>{`${dayLabel(entry.day)}: ${entry.imported} imported from history`}</title>
              </rect>
            )}
            <rect x={x} y={baseline - height} width={slot * 0.64} height={height} rx={3}
              fill={isToday ? "var(--coral)" : "var(--chart-2)"}>
              <title>{`${dayLabel(entry.day)}: ${entry.count}`}</title>
            </rect>
            {(index % 2 === 0 || isToday) && (
              <text x={x + slot * 0.32} y={CHART_HEIGHT - 8} textAnchor="middle">{dayLabel(entry.day)}</text>
            )}
          </g>
        );
      })}
      <line x1={PAD.left} x2={CHART_WIDTH - PAD.right} y1={y(target)} y2={y(target)}
        stroke="var(--cream-muted)" strokeDasharray="5 4" />
      <text x={CHART_WIDTH - PAD.right} y={y(target) - 5} textAnchor="end">Target {target}</text>
    </svg>
  );
}

export function CumulativeLines({ points }: { points: { day: string; applied: number; target: number }[] }) {
  const top = niceMax(Math.max(1, ...points.map((point) => Math.max(point.applied, point.target))));
  const step = PLOT_WIDTH / Math.max(points.length - 1, 1);
  const x = (index: number) => PAD.left + index * step;
  const y = (value: number) => PAD.top + PLOT_HEIGHT - (value / top) * PLOT_HEIGHT;
  const path = (pick: (point: (typeof points)[number]) => number) =>
    points.map((point, index) => `${index === 0 ? "M" : "L"}${x(index).toFixed(1)} ${y(pick(point)).toFixed(1)}`).join(" ");
  const last = points.length - 1;

  return (
    <svg className="chart" viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`} role="img"
      aria-label="Cumulative applications compared with the target pace">
      {[0, top / 2, top].map((tick) => (
        <g key={tick}>
          <line x1={PAD.left} x2={CHART_WIDTH - PAD.right} y1={y(tick)} y2={y(tick)} stroke="var(--border)" />
          <text x={PAD.left - 6} y={y(tick) + 4} textAnchor="end">{tick}</text>
        </g>
      ))}
      {points.length > 0 && (
        <>
          <path d={path((point) => point.target)} fill="none" stroke="var(--cream-muted)" strokeDasharray="5 4" strokeWidth={1.5} />
          <path d={path((point) => point.applied)} fill="none" stroke="var(--chart-4)" strokeWidth={2.5} strokeLinejoin="round" />
          <circle cx={x(last)} cy={y(points[last].applied)} r={4} fill="var(--coral)" />
          <text x={PAD.left} y={CHART_HEIGHT - 8}>{dayLabel(points[0].day)}</text>
          <text x={CHART_WIDTH - PAD.right} y={CHART_HEIGHT - 8} textAnchor="end">{dayLabel(points[last].day)}</text>
        </>
      )}
    </svg>
  );
}

export function Sparkline({ days }: { days: DayCount[] }) {
  const width = 200;
  const height = 32;
  const top = Math.max(1, ...days.map((entry) => entry.count));
  const step = width / Math.max(days.length - 1, 1);
  const points = days.map((entry, index) => `${(index * step).toFixed(1)},${(height - 3 - (entry.count / top) * (height - 6)).toFixed(1)}`);
  return (
    <svg className="sparkline" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true">
      <polyline points={points.join(" ")} fill="none" stroke="var(--chart-4)" strokeWidth={2} vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

const FUNNEL_COLOURS = ["var(--chart-1)", "var(--chart-2)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--coral)"];

export function Funnel({ rows }: { rows: { name: string; count: number }[] }) {
  const widest = Math.max(1, ...rows.map((row) => row.count));
  return (
    <div className="funnel">
      {rows.map((row, index) => (
        <div key={row.name} className="funnel-row">
          <span className="name">{row.name}</span>
          <div>
            <div className="bar-fill" style={{ width: `${(row.count / widest) * 100}%`, background: FUNNEL_COLOURS[index % FUNNEL_COLOURS.length] }} />
          </div>
          <span className="figure-cell">{row.count.toLocaleString("en-AU")}</span>
        </div>
      ))}
    </div>
  );
}

export function Histogram({ buckets }: { buckets: { label: string; count: number; worth_applying: boolean }[] }) {
  const top = niceMax(Math.max(1, ...buckets.map((bucket) => bucket.count)));
  const slot = PLOT_WIDTH / Math.max(buckets.length, 1);
  const y = (value: number) => PAD.top + PLOT_HEIGHT - (value / top) * PLOT_HEIGHT;
  return (
    <svg className="chart" viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`} role="img" aria-label="Jobs by fit score">
      {[0, top / 2, top].map((tick) => (
        <g key={tick}>
          <line x1={PAD.left} x2={CHART_WIDTH - PAD.right} y1={y(tick)} y2={y(tick)} stroke="var(--border)" />
          <text x={PAD.left - 6} y={y(tick) + 4} textAnchor="end">{tick}</text>
        </g>
      ))}
      {buckets.map((bucket, index) => {
        const height = (bucket.count / top) * PLOT_HEIGHT;
        const x = PAD.left + index * slot + slot * 0.15;
        return (
          <g key={bucket.label}>
            <rect x={x} y={PAD.top + PLOT_HEIGHT - height} width={slot * 0.7} height={height} rx={3}
              fill={bucket.worth_applying ? "var(--coral)" : "var(--chart-2)"}>
              <title>{`${bucket.label}: ${bucket.count}`}</title>
            </rect>
            <text x={x + slot * 0.35} y={CHART_HEIGHT - 8} textAnchor="middle">{bucket.label}</text>
          </g>
        );
      })}
    </svg>
  );
}

const SOURCE_COLOURS = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)"];

export function sourceColour(index: number): string {
  return SOURCE_COLOURS[index % SOURCE_COLOURS.length];
}
