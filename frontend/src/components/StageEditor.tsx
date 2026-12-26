import { useState } from "react";

import { api } from "../api/client";
import type { Application, ApplicationStatus } from "../api/types";
import { useBusy } from "../hooks/useBusy";
import { ErrorNote } from "./ErrorNote";

const STATUSES: ApplicationStatus[] = [
  "applied",
  "waiting",
  "assessment",
  "interview",
  "offer",
  "rejected",
  "closed",
  "withdrawn",
];

export function StageEditor({ application, onSaved }: { application: Application; onSaved: () => void }) {
  const [status, setStatus] = useState<ApplicationStatus>(application.status);
  const [dueOn, setDueOn] = useState(application.due_on ?? "");
  const [link, setLink] = useState(application.action_url);
  const { busy, error, run } = useBusy();

  async function save() {
    const saved = await run(async () => {
      if (status !== application.status) {
        await api.patch(`/applications/${application.id}/status`, { status });
      }
      await api.patch(`/applications/${application.id}`, { due_on: dueOn || null, action_url: link });
    });
    if (saved) onSaved();
  }

  return (
    <div className="stack" style={{ marginTop: 8 }}>
      <div className="row">
        <label style={{ flex: "1 1 140px" }}>
          <span className="small muted">Stage</span>
          <select value={status} onChange={(event) => setStatus(event.target.value as ApplicationStatus)}>
            {[...new Set([application.status, ...STATUSES])].map((option) => (
              <option key={option} value={option}>{option.replace("_", " ")}</option>
            ))}
          </select>
        </label>
        <label style={{ flex: "1 1 140px" }}>
          <span className="small muted">Due date</span>
          <input type="date" value={dueOn} onChange={(event) => setDueOn(event.target.value)} />
        </label>
      </div>
      <label>
        <span className="small muted">Link (assessment, interview or offer)</span>
        <input value={link} onChange={(event) => setLink(event.target.value)} placeholder="https://" />
      </label>
      <div className="row">
        <button disabled={busy} onClick={save}>Save stage</button>
      </div>
      <ErrorNote message={error} />
    </div>
  );
}
