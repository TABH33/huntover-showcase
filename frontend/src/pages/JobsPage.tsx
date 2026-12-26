import { useMemo, useState } from "react";

import { api } from "../api/client";
import type { Job } from "../api/types";
import { JobLink } from "../components/JobLink";
import { Page } from "../components/Page";
import { useResource } from "../hooks/useResource";

const THRESHOLDS = [
  { label: "60 and above", value: 60 },
  { label: "All scored", value: 1 },
];
const SHOWN_LIMIT = 200;

export function JobsPage() {
  const [minimum, setMinimum] = useState(60);
  const [search, setSearch] = useState("");
  const jobs = useResource(() => api.get<Job[]>(`/jobs?min_score=${minimum}`), [minimum]);

  const shown = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const matching = (jobs.data ?? []).filter((job) =>
      `${job.title} ${job.company}`.toLowerCase().includes(needle),
    );
    return matching.sort((a, b) => (b.fit_score ?? 0) - (a.fit_score ?? 0)).slice(0, SHOWN_LIMIT);
  }, [jobs.data, search]);

  return (
    <Page title="Jobs" subtitle={`${shown.length} shown`} error={jobs.error} loading={jobs.loading && !jobs.data}>
      <div className="row" style={{ margin: "12px 0" }}>
        <select aria-label="Minimum score" value={minimum} onChange={(event) => setMinimum(Number(event.target.value))} style={{ width: 200 }}>
          {THRESHOLDS.map((option) => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
        <input aria-label="Search jobs" placeholder="Search title or company" value={search} onChange={(event) => setSearch(event.target.value)} style={{ maxWidth: 320 }} />
      </div>
      <table>
        <thead>
          <tr><th>Score</th><th>Role</th><th>Company</th><th>Location</th><th>Link</th></tr>
        </thead>
        <tbody>
          {shown.map((job) => (
            <tr key={job.id}>
              <td><span className="score">{job.fit_score}</span></td>
              <td>
                <JobLink id={job.id}>{job.title}</JobLink>
                {job.thin_ad && <span className="label-chip"> title-based</span>}
                {job.application && <div className="small muted">{job.application.summary}</div>}
              </td>
              <td>{job.company}</td>
              <td className="muted">{job.location}</td>
              <td>{job.url && <a href={job.url} target="_blank" rel="noreferrer" className="button compact">Open</a>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Page>
  );
}
