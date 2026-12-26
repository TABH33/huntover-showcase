import { useState } from "react";

import { api } from "../api/client";
import type { OutboundEmail } from "../api/types";
import { useBusy } from "../hooks/useBusy";
import { ErrorNote } from "./ErrorNote";
import { formatDate } from "./format";

export function EmailApproval({ email, onChanged }: { email: OutboundEmail; onChanged: () => void }) {
  const { busy, error, run } = useBusy();
  const [body, setBody] = useState(email.body);
  const [editing, setEditing] = useState(false);

  async function act(path: string) {
    if (await run(() => api.post(path))) onChanged();
  }

  return (
    <article className="card stack" aria-label={`Email to ${email.company}`}>
      <div className="row spread">
        <div>
          <h3>{email.subject}</h3>
          <p className="muted small">To {email.to_address}</p>
        </div>
        {email.fit_score !== null && <span className="score" title="Fit score">{email.fit_score}</span>}
      </div>
      {email.attachments && email.attachments.length > 0 && (
        <p className="muted small">Attached: {email.attachments.join(", ")}</p>
      )}
      {email.flags.length > 0 && (
        <p className="small">Needs a careful read: {email.flags.join("; ")}</p>
      )}
      {editing ? (
        <textarea rows={10} value={body} onChange={(event) => setBody(event.target.value)} />
      ) : (
        <pre className="copy">{body}</pre>
      )}
      <div className="row">
        {editing ? (
          <button
            className="compact"
            disabled={busy}
            onClick={async () => {
              if (await run(() => api.put(`/outbox/${email.id}`, { body }))) {
                setEditing(false);
                onChanged();
              }
            }}
          >
            Save edit
          </button>
        ) : (
          <button className="compact" disabled={busy} onClick={() => setEditing(true)}>
            Edit
          </button>
        )}
        <button className="compact" disabled={busy} onClick={() => act(`/outbox/${email.id}/cancel`)}>
          Cancel
        </button>
        <button className="primary" disabled={busy || editing} onClick={() => act(`/outbox/${email.id}/approve`)}>
          Approve and queue
        </button>
      </div>
      {email.scheduled_for && <p className="muted small">Scheduled {formatDate(email.scheduled_for)}</p>}
      <ErrorNote message={error} />
    </article>
  );
}
