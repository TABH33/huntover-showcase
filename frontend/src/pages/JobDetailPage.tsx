import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { CompanyResearch, Job, Letter } from "../api/types";
import { CopyButton } from "../components/CopyButton";
import { ErrorNote } from "../components/ErrorNote";
import { Page } from "../components/Page";
import { PasteBox } from "../components/PasteBox";
import { PinButton } from "../components/PinButton";
import { ResolverStatus } from "../components/ResolverStatus";
import { useBusy } from "../hooks/useBusy";
import { useResource } from "../hooks/useResource";

const SOURCE_NAMES: Record<string, string> = { seek: "SEEK", linkedin: "LinkedIn", indeed: "Indeed" };

function sourceName(source: string): string {
  const found = Object.keys(SOURCE_NAMES).find((marker) => source.toLowerCase().includes(marker));
  return found ? SOURCE_NAMES[found] : source || "Unknown";
}

export function JobDetailPage() {
  const jobId = Number(useParams().jobId);
  const job = useResource(() => api.get<Job>(`/jobs/${jobId}`), [jobId]);
  const letters = useResource(() => api.get<Letter[]>(`/jobs/${jobId}/cover-letters`), [jobId]);
  const research = useResource(() => api.get<CompanyResearch | null>(`/jobs/${jobId}/research`), [jobId]);
  const [improving, setImproving] = useState(false);
  const { busy, error, run } = useBusy();
  const navigate = useNavigate();

  const data = job.data;
  const latest = letters.data?.at(-1) ?? null;

  async function writeLetter() {
    const path = data?.thin_ad ? "title-based-letter" : "cover-letter";
    if (await run(() => api.post(`/jobs/${jobId}/${path}`))) letters.reload();
  }

  async function markApplied() {
    if (await run(() => api.post(`/action-center/jobs/${jobId}/applied`))) job.reload();
  }

  async function dismiss() {
    if (await run(() => api.post(`/jobs/${jobId}/dismiss`))) navigate("/jobs");
  }

  return (
    <Page title={data?.title ?? "Job"} subtitle={data?.company} error={job.error} loading={job.loading && !data}>
      {data && (
        <>
          <div className="row spread">
            <p className="muted">
              {sourceName(data.source)}
              {data.location && ` · ${data.location}`}
              {data.salary && ` · ${data.salary}`}
            </p>
            <span className="row">
              {data.fit_score !== null && <span className="score" title="Fit score">{data.fit_score}</span>}
              <PinButton jobId={jobId} pinned={data.pinned} onChanged={job.reload} />
              {data.url && (
                <a className="button compact" href={data.url} target="_blank" rel="noreferrer">
                  Open job
                </a>
              )}
            </span>
          </div>
          {data.application && <p className="muted small">{data.application.summary}</p>}

          <h2>Why this score</h2>
          <div className="card stack">
            {data.fit_reasons.length === 0 && <p className="muted">Not scored yet.</p>}
            <ul style={{ margin: 0, paddingLeft: 18 }}>
              {data.fit_reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
            {data.missing_skills.length > 0 && (
              <p className="muted small">Missing skills: {data.missing_skills.join(", ")}</p>
            )}
          </div>

          <h2>Ad</h2>
          <div className="card stack">
            {data.thin_ad ? (
              <>
                <p>
                  <span className="label-chip">title-based</span> The full ad has not been found. Letters are
                  written from the title, company research and your profile only.
                </p>
                <button className="quiet-link" aria-expanded={improving} onClick={() => setImproving(!improving)}>
                  Improve with full ad (optional)
                </button>
                {improving && <PasteBox jobId={jobId} onSaved={job.reload} />}
              </>
            ) : (
              <pre className="copy">{data.description}</pre>
            )}
          </div>

          <h2>Employer site</h2>
          <div className="card">
            <ResolverStatus job={data} />
          </div>

          <h2>Company research</h2>
          <div className="card stack">
            {!research.data && <p className="muted">No research cached yet.</p>}
            {research.data && (
              <>
                <p>{research.data.summary}</p>
                {research.data.product && <p className="muted small">Product: {research.data.product}</p>}
                {research.data.tech_stack.length > 0 && (
                  <p className="muted small">Tech: {research.data.tech_stack.join(", ")}</p>
                )}
                <p className="muted small">{research.data.basis}</p>
              </>
            )}
          </div>

          <h2>Cover letter</h2>
          <div className="card stack">
            {!latest && <p className="muted">No letter yet.</p>}
            {latest && (
              <>
                <div className="row spread">
                  <span className="small muted">
                    Version {latest.version}
                    {latest.title_based && <span className="label-chip"> title-based</span>}
                  </span>
                  <span className="row">
                    <CopyButton text={latest.text} />
                    <a className="button compact" href={api.downloadUrl(`/jobs/${jobId}/cover-letter/file`)}>
                      Download .docx
                    </a>
                  </span>
                </div>
                <pre className="copy">{latest.text}</pre>
              </>
            )}
          </div>

          <div className="row" style={{ marginTop: 24 }}>
            {latest ? (
              <button className="primary" disabled={busy} onClick={markApplied}>Mark as applied</button>
            ) : (
              <button className="primary" disabled={busy} onClick={writeLetter}>
                {busy ? "Writing…" : "Write letter"}
              </button>
            )}
            {latest && <button disabled={busy} onClick={writeLetter}>Write a new version</button>}
            <button disabled={busy} onClick={dismiss}>Dismiss</button>
          </div>
          <ErrorNote message={error} />
        </>
      )}
    </Page>
  );
}
