import { api } from "../../api/client";
import type { ActionItem } from "../../api/types";
import { useBusy } from "../../hooks/useBusy";
import { ActionCard } from "../ActionCard";
import { ErrorNote } from "../ErrorNote";
import { countdownLabel } from "../format";

export function StageAction({ item, onChanged }: { item: ActionItem; onChanged: () => void }) {
  const { busy, error, run } = useBusy();
  const isAssessment = item.kind === "assessment";
  const countdown = countdownLabel(item.due_on);

  async function done() {
    const finished = await run(() => api.patch(`/applications/${item.application_id}/status`, { status: "waiting" }));
    if (finished) onChanged();
  }

  return (
    <ActionCard item={item}>
      {countdown && <strong role="timer" aria-label="Time left">{countdown}</strong>}
      {item.url && (
        <a className={isAssessment ? "button primary" : "button"} href={item.url} target="_blank" rel="noreferrer">
          {isAssessment ? "Start assessment" : "Open link"}
        </a>
      )}
      {isAssessment && (
        <button disabled={busy} onClick={done}>
          Mark assessment done
        </button>
      )}
      <ErrorNote message={error} />
    </ActionCard>
  );
}
