import { useState } from "react";

import { api } from "../api/client";
import type { Application, StatusEvent } from "../api/types";
import { formatDate } from "../components/format";
import { Page } from "../components/Page";
import { StageEditor } from "../components/StageEditor";
import { StatusPill } from "../components/StatusPill";
import { useResource } from "../hooks/useResource";

function History({ applicationId }: { applicationId: number }) {
  const history = useResource(() => api.get<StatusEvent[]>(`/applications/${applicationId}/history`));
  return (
    <ul className="small muted" aria-label="Status history">
      {(history.data ?? []).map((event) => (
        <li key={event.created_at + event.to_status}>
          {formatDate(event.created_at)}: {event.from_status || "new"} → {event.to_status} ({event.source})
          {event.note && ` – ${event.note}`}
        </li>
      ))}
    </ul>
  );
}

export function ApplicationsPage() {
  const applications = useResource(() => api.get<Application[]>("/applications"));
  const [open, setOpen] = useState<number | null>(null);
  const rows = [...(applications.data ?? [])].reverse();

  return (
    <Page title="Applications" subtitle={`${rows.length} tracked`} error={applications.error} loading={applications.loading && !applications.data}>
      <table>
        <thead>
          <tr><th>Role</th><th>Status</th><th>Applied</th><th>Follow up</th><th /></tr>
        </thead>
        <tbody>
          {rows.map((application) => (
            <tr key={application.id}>
              <td>
                <strong>{application.title}</strong>
                <div className="muted small">{application.company}</div>
                {open === application.id && (
                  <>
                    <StageEditor application={application} onSaved={applications.reload} />
                    <History applicationId={application.id} />
                  </>
                )}
              </td>
              <td><StatusPill status={application.status} /></td>
              <td>{formatDate(application.applied_at)}</td>
              <td>{formatDate(application.follow_up_on)}</td>
              <td>
                <button onClick={() => setOpen(open === application.id ? null : application.id)}>
                  {open === application.id ? "Close" : "Details"}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Page>
  );
}
