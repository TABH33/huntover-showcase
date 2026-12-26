import { useState } from "react";

import { api } from "../api/client";
import type { AnalyticsOverview, AnalyticsRange } from "../api/types";
import { CumulativeLines, Histogram, Sparkline, sourceColour } from "../components/charts";
import { ErrorNote } from "../components/ErrorNote";
import { Kpi } from "../components/Kpi";
import { percentLabel } from "../components/format";
import { SkeletonCards } from "../components/Skeleton";
import { useResource } from "../hooks/useResource";

const RANGES: { value: AnalyticsRange; label: string }[] = [
  { value: "7d", label: "7 days" },
  { value: "30d", label: "30 days" },
  { value: "all", label: "All time" },
];

export function AnalyticsPage() {
  const [range, setRange] = useState<AnalyticsRange>("30d");
  const overview = useResource(() => api.get<AnalyticsOverview>(`/analytics/overview?range=${range}`), [range]);
  const data = overview.data;
  const leadRate = data ? Math.max(0, ...data.channels.map((channel) => channel.response_rate ?? 0)) : 0;

  return (
    <section>
      <div className="page-head">
        <div>
          <p className="eyebrow">How the hunt is going</p>
          <h1>Analytics</h1>
        </div>
        <div className="segmented" role="group" aria-label="Date range">
          {RANGES.map((option) => (
            <button key={option.value} aria-pressed={range === option.value} onClick={() => setRange(option.value)}>
              {option.label}
            </button>
          ))}
        </div>
      </div>
      <ErrorNote message={overview.error} />
      {overview.loading && !data && (
        <>
          <SkeletonCards count={4} label="Loading the numbers" />
          <div style={{ marginTop: 16 }}><SkeletonCards count={4} tall label="Loading the charts" /></div>
        </>
      )}

      {data && (
        <>
          <div className="kpis">
            <Kpi label="Applications" value={data.applications}>
              <Sparkline days={data.per_day} />
            </Kpi>
            <Kpi label="Response rate" value={percentLabel(data.response_rate)} note={`${data.replies} replies`} />
            <Kpi label="Median days to reply" value={data.median_days_to_reply ?? "–"}
              note={data.median_days_to_reply === null ? "No replies yet" : undefined} />
            <Kpi label="Time saved" value={`${data.hours_saved}`} unit="hours" note="At 30 minutes per application" tone="up" />
          </div>

          <div className="panels" style={{ marginTop: 16 }}>
            <div className="card">
              <div className="panel-head">
                <h2>Cumulative applications</h2>
                <div className="legend">
                  <span><i className="swatch" style={{ background: "var(--chart-4)" }} /> Applied</span>
                  <span><i className="swatch" style={{ background: "var(--cream-muted)" }} /> Target pace</span>
                </div>
              </div>
              <CumulativeLines points={data.cumulative} />
            </div>
            <div className="card">
              <div className="panel-head"><h2>Response rate by channel</h2></div>
              <div className="rate-rows">
                {data.channels.map((channel) => (
                  <div key={channel.channel} className="rate-row">
                    <span>{channel.label}<div className="muted small">{channel.replies} of {channel.applications}</div></span>
                    <div className="track">
                      <span className={(channel.response_rate ?? 0) === leadRate && leadRate > 0 ? "lead" : ""}
                        style={{ width: `${Math.min(100, channel.response_rate ?? 0)}%` }} />
                    </div>
                    <span className="figure-cell">{percentLabel(channel.response_rate)}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="panels" style={{ marginTop: 16 }}>
            <div className="card">
              <div className="panel-head">
                <h2>Fit scores</h2>
                <span className="hint">Coral: worth applying (60+)</span>
              </div>
              <Histogram buckets={data.fit_histogram} />
            </div>
            <div className="card">
              <div className="panel-head"><h2>Where jobs come from</h2></div>
              <div className="stacked" role="img" aria-label="Job sources">
                {data.sources.map((source, index) => (
                  <span key={source.label} title={`${source.label}: ${source.count}`}
                    style={{ width: `${source.share * 100}%`, background: sourceColour(index) }} />
                ))}
              </div>
              <div className="legend" style={{ marginTop: 14 }}>
                {data.sources.map((source, index) => (
                  <span key={source.label}><i className="swatch" style={{ background: sourceColour(index) }} /> {source.label}</span>
                ))}
              </div>
              <div className="source-grid">
                {data.sources.map((source) => (
                  <div key={source.label}>
                    {source.label} <strong>{source.count.toLocaleString("en-AU")}</strong>
                    <div className="muted small">{source.companies} companies · {source.title_only} title-only</div>
                  </div>
                ))}
              </div>
              {data.insight && <p className="insight">{data.insight}</p>}
            </div>
          </div>
        </>
      )}
    </section>
  );
}
