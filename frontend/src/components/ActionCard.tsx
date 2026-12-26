import type { ReactNode } from "react";

import { api } from "../api/client";
import type { ActionItem } from "../api/types";
import { CopyButton } from "./CopyButton";
import { JobLink } from "./JobLink";

export function OpenJobLink({ url, primary = false }: { url: string; primary?: boolean }) {
  if (!url) return null;
  return (
    <a className={primary ? "button primary" : "button compact"} href={url} target="_blank" rel="noreferrer">
      Open job
    </a>
  );
}

export function AssistLink({ url }: { url: string }) {
  if (!url) return null;
  return (
    <a className="button primary" href={url} target="_blank" rel="noreferrer" title="Opens the form; the HuntØver browser extension fills it">
      Apply with assist
    </a>
  );
}

export function ActionCard({ item, children }: { item: ActionItem; children?: ReactNode }) {
  return (
    <article className="card stack" aria-label={`${item.title} at ${item.company}`}>
      <div className="row spread">
        <div>
          <h3>
            <JobLink id={item.job_id}>{item.title}</JobLink>
          </h3>
          <p className="muted">
            {item.company}
            {item.pinned && <span className="pill waiting"> Pinned</span>}
          </p>
        </div>
        {item.score !== null && <span className="score" title="Fit score">{item.score}</span>}
      </div>
      <p>{item.reason}</p>
      {item.blocks.map((block) => (
        <details key={block.label} open={item.blocks.length <= 3}>
          <summary className="row spread small">
            <span>{block.label}</span>
            <CopyButton text={block.text} />
          </summary>
          <pre className="copy">{block.text}</pre>
        </details>
      ))}
      <div className="row">
        {item.downloads.map((download) => (
          <a key={download.url} className="button" href={api.downloadUrl(download.url)}>
            {download.label}
          </a>
        ))}
        {children}
      </div>
    </article>
  );
}
