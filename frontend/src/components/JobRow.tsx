import type { Job } from "../api/types";
import { JobLink } from "./JobLink";

export function TopJobRow({ job }: { job: Job }) {
  return (
    <div className="row spread">
      <div>
        <JobLink id={job.id}>{job.title}</JobLink> <span className="muted">· {job.company}</span>
        {job.thin_ad && <span className="label-chip"> title-based</span>}
        {job.application && <div className="small muted">{job.application.summary}</div>}
      </div>
      <span className="score">{job.fit_score ?? "–"}</span>
    </div>
  );
}
