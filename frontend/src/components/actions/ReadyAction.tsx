import { api } from "../../api/client";
import type { ActionItem } from "../../api/types";
import { useBusy } from "../../hooks/useBusy";
import { ActionCard, AssistLink, OpenJobLink } from "../ActionCard";
import { ErrorNote } from "../ErrorNote";
import { useAnnounceApplied } from "../UndoApplied";
import { PinButton } from "../PinButton";

export function ReadyAction({ item, onChanged }: { item: ActionItem; onChanged: () => void }) {
  const { busy, error, run } = useBusy();
  const announceApplied = useAnnounceApplied();

  async function writeLetter() {
    if (await run(() => api.post(`/jobs/${item.job_id}/cover-letter`))) onChanged();
  }

  async function markApplied() {
    if (await run(() => api.post(`/action-center/jobs/${item.job_id}/applied`))) {
      announceApplied({ jobId: item.job_id as number, title: item.title });
      onChanged();
    }
  }

  return (
    <ActionCard item={item}>
      <OpenJobLink url={item.url} />
      {item.letter_ready && <AssistLink url={item.assist_url} />}
      {!item.letter_ready && (
        <button className="primary" disabled={busy} onClick={writeLetter}>
          {busy ? "Writing…" : "Write cover letter"}
        </button>
      )}
      <button
        className={item.letter_ready ? "primary" : undefined}
        disabled={busy}
        onClick={markApplied}
        title={item.letter_ready ? undefined : "Recorded as applied without a letter"}
      >
        Mark as applied
      </button>
      {item.job_id !== null && <PinButton jobId={item.job_id} pinned={item.pinned} onChanged={onChanged} />}
      <ErrorNote message={error} />
    </ActionCard>
  );
}
