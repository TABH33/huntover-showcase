import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { ActionItem, Digest, OutboxSummary, TodayStats } from "../api/types";
import { AutopilotToggle } from "../components/Autopilot";
import { DailyTargetCard } from "../components/DailyTargetCard";
import { DailyBars, Funnel } from "../components/charts";
import { ErrorNote } from "../components/ErrorNote";
import { Kpi, Meter } from "../components/Kpi";
import { JobLink } from "../components/JobLink";
import { OutboxPanel, ResolverPanel } from "../components/OutboxPanel";
import { fitTone, formatDate, greeting, percent, percentLabel, replyText, sourceName } from "../components/format";
import { SkeletonCards, SkeletonRows } from "../components/Skeleton";
import { useResource } from "../hooks/useResource";

const TOP_MATCHES = 5;

function firstName(fullName: string): string {
  return fullName.trim().split(/\s+/)[0] ?? "";
}

function changeNote(thisWeek: number, lastWeek: number): { text: string; tone?: "up" } {
  if (lastWeek === 0) return { text: "First week of data" };
  const change = Math.round(((thisWeek - lastWeek) / lastWeek) * 100);
  return { text: `${change >= 0 ? "+" : ""}${change}% vs last week`, tone: change >= 0 ? "up" : undefined };
}

function importedNote(imported: number): string | undefined {
  return imported > 0 ? `${imported} imported from history not counted` : undefined;
}

function NeedsYou({ items, pendingEmails, loading }: { items: ActionItem[]; pendingEmails: number; loading: boolean }) {
  const assessments = items.filter((item) => item.kind === "assessment").slice(0, 2);
  const ready = items.filter((item) => item.kind === "ready_to_apply").length;
  const quick = items.filter((item) => item.kind === "quick_apply").length;
  const rows = [
    ...assessments.map((item) => ({
      key: item.key,
      title: `${item.company}: ${item.title}`,
      sub: item.due_on ? `Due ${formatDate(item.due_on)}` : "Assessment",
      due: true,
      action: "Open",
    })),
    ...(ready > 0 ? [{ key: "ready", title: `${ready} ready to apply`, sub: "Letter written, one tap to open", due: false, action: "Review" }] : []),
    ...(quick > 0 ? [{ key: "quick", title: `${quick} quick apply`, sub: "SEEK, LinkedIn and Indeed", due: false, action: "Open" }] : []),
    ...(pendingEmails > 0 ? [{ key: "emails", title: `${pendingEmails} emails to approve`, sub: "Preview before autopilot sends", due: false, action: "Approve" }] : []),
  ];
  return (
    <div className="card">
      <div className="panel-head"><h2>Needs you</h2></div>
      <div className="needs" style={{ marginTop: 14 }}>
        {loading && <SkeletonRows label="Loading the queue" />}
        {!loading && rows.length === 0 && <p className="muted">Nothing is waiting for you.</p>}
        {rows.map((row) => (
          <div key={row.key} className="needs-row">
            <div>
              <div className="title">{row.title}</div>
              <div className={`sub ${row.due ? "due" : ""}`}>{row.sub}</div>
            </div>
            <Link to="/action-center">{row.action}</Link>
          </div>
        ))}
      </div>
    </div>
  );
}

export function TodayPage() {
  const stats = useResource(() => api.get<TodayStats>("/analytics/today"));
  const digest = useResource(() => api.get<Digest>("/digest"));
  const outbox = useResource(() => api.get<OutboxSummary>("/outbox/summary"));
  const items = useResource(() => api.get<ActionItem[]>("/action-center"));
  const profile = useResource(() => api.get<{ full_name: string }>("/profile"));

  const today = stats.data;
  const data = digest.data;
  const name = firstName(profile.data?.full_name ?? "");
  const week = today ? changeNote(today.applied_this_week, today.applied_last_week) : null;
  const dateLine = new Date().toLocaleDateString("en-AU", { weekday: "long", day: "numeric", month: "long" });

  return (
    <section>
      <div className="page-head">
        <div>
          <p className="eyebrow">{dateLine}</p>
          <h1>{greeting()}{name ? `, ${name}` : ""}</h1>
        </div>
        <div className="row">
          <AutopilotToggle />
          <Link to="/action-center" className="button primary">Open Action Center</Link>
        </div>
      </div>
      <ErrorNote message={stats.error || digest.error} />

      {!today && stats.loading && (
        <>
          <SkeletonCards count={5} label="Loading the numbers" />
          <div style={{ marginTop: 16 }}><SkeletonCards count={2} tall label="Loading the charts" /></div>
        </>
      )}

      {today && (
        <>
          <div className="kpis">
            <Kpi label="Applied today" value={today.applied_today} unit={`/ ${today.daily_target} target`}>
              <Meter used={today.applied_today} cap={today.daily_target} label="Applied today" />
            </Kpi>
            <Kpi label="Applied this week" value={today.applied_this_week}
              note={today.week_change_ready ? week?.text : importedNote(today.imported_total)}
              tone={today.week_change_ready ? week?.tone : undefined} />
            <Kpi label="Response rate" value={percentLabel(today.response_rate)}
              note={`${today.replies_30_days} replies from ${today.applied_30_days} applications (30 days)`} />
            <Kpi label="Interviews & assessments" value={today.interviews_and_assessments}
              note={today.next_due_on ? `Next: ${today.next_due_company}, ${formatDate(today.next_due_on)}` : "None due"}
              tone={today.next_due_on ? "due" : undefined} />
            {data && (
              <Kpi label="Premium AI usage" value={`${percent(data.usage.tokens_today, data.usage.token_cap)}%`}
                note={`${data.usage.calls_today} of ${data.usage.call_cap} calls today`}>
                <Meter used={data.usage.tokens_today} cap={data.usage.token_cap} label="Tokens" />
              </Kpi>
            )}
          </div>

          <div className="panels" style={{ marginTop: 16 }}>
            <div className="card">
              <div className="panel-head">
                <h2>Applications per day</h2>
                <span className="hint">Last 14 days</span>
              </div>
              <DailyBars days={today.per_day} target={today.daily_target} />
              {today.imported_total > 0 && (
                <div className="legend" style={{ marginTop: 10 }}>
                  <span><i className="swatch" style={{ background: "var(--chart-2)" }} /> Applied live</span>
                  <span><i className="swatch imported" /> Imported from history ({today.imported_total})</span>
                </div>
              )}
            </div>
            <div className="card">
              <div className="panel-head">
                <h2>Pipeline</h2>
                <span className="hint">Last 30 days</span>
              </div>
              <Funnel rows={[
                { name: "Jobs found", count: today.pipeline.jobs_found },
                { name: "Fit 50+", count: today.pipeline.fit_50_plus },
                { name: "Fit 60+", count: today.pipeline.fit_60_plus },
                { name: "Applied", count: today.pipeline.applied },
                { name: "Replied", count: today.pipeline.replied },
                { name: "Interview", count: today.pipeline.interviews },
              ]} />
            </div>
          </div>
        </>
      )}

      <div className="panels" style={{ marginTop: 16 }}>
        <div className="card">
          <div className="panel-head">
            <h2>Top matches</h2>
            <Link to="/jobs" className="hint">View all</Link>
          </div>
          {!data && digest.loading && <SkeletonRows label="Loading top matches" />}
          {data && data.top_jobs.length === 0 && <p className="muted">No qualified jobs yet.</p>}
          {data && data.top_jobs.length > 0 && (
            <table className="top-table">
              <thead><tr><th>Role</th><th>Company</th><th>Source</th><th>Fit</th></tr></thead>
              <tbody>
                {data.top_jobs.slice(0, TOP_MATCHES).map((job) => (
                  <tr key={job.id}>
                    <td><JobLink id={job.id}>{job.title}</JobLink></td>
                    <td>{job.company}<div className="muted small">{job.location}</div></td>
                    <td>{sourceName(job.source, job.ats_kind)}</td>
                    <td><span className={`fit-badge ${fitTone(job.fit_score)}`}>{job.fit_score ?? "–"}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        <NeedsYou items={items.data ?? []} pendingEmails={outbox.data?.pending_approval ?? 0} loading={items.loading || outbox.loading} />
      </div>

      <div className="panels" style={{ marginTop: 16 }}>
        {data && <DailyTargetCard target={data.daily_target} waiting={data.waiting.by_kind} outbox={outbox.data} />}
        <ResolverPanel />
        <OutboxPanel />
      </div>

      {data && (
        <>
          <h2>Replies</h2>
          <div className="card stack">
            {data.replies.length === 0 && <p className="muted">No replies in the last day.</p>}
            {data.replies.map((reply) => (
              <div key={`${reply.application_id}-${reply.received_at}`} className="row spread">
                <span>
                  <strong>{reply.company}</strong> <span className="muted">· {reply.title}</span>
                </span>
                <span className="row">
                  <span className="muted small">{formatDate(reply.received_at)}</span>
                  <span className={`pill ${reply.status}`}>{replyText(reply.status, reply.due_on)}</span>
                </span>
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
