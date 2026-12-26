import type { Job } from "../api/types";

const ATS_NAMES: Record<string, string> = {
  greenhouse: "Greenhouse",
  lever: "Lever",
  ashby: "Ashby",
  smartrecruiters: "SmartRecruiters",
  workable: "Workable",
  jobadder: "JobAdder",
};

export function describeResolver(job: Job): string[] {
  if (!job.resolver_checked_at) return ["Not checked yet. The daily run looks at the employer's own site."];
  const lines: string[] = [];
  if (job.resolver_status === "full_ad") lines.push("Full ad found on the employer's job board.");
  if (job.resolver_status === "no_site") lines.push("No verifiable employer website was found.");
  if (job.careers_url) lines.push(`Careers page: ${job.careers_url}`);
  if (job.ats_kind) lines.push(`Applicant tracking system: ${ATS_NAMES[job.ats_kind] ?? job.ats_kind}`);
  if (job.apply_email) {
    lines.push(`Application email: ${job.apply_email} (published at ${job.apply_email_source})`);
    if (job.apply_email_context) lines.push(`Page text: \u201c${job.apply_email_context}\u201d`);
  }
  if (job.portal_only) lines.push("The employer takes applications through its portal only. No email will be sent.");
  return lines;
}

export function ResolverStatus({ job }: { job: Job }) {
  return (
    <ul className="stack" style={{ gap: 4, paddingLeft: 18, margin: 0 }}>
      {describeResolver(job).map((line) => (
        <li key={line}>{line}</li>
      ))}
    </ul>
  );
}
