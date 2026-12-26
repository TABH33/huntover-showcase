import { api } from "../../api/client";
import type { ActionItem } from "../../api/types";
import { useBusy } from "../../hooks/useBusy";
import { ActionCard, OpenJobLink } from "../ActionCard";
import { ErrorNote } from "../ErrorNote";

const RESOLVE_LABEL = { employer_activity: "Mark handled", needs_action: "Mark done" } as const;

type Resolvable = keyof typeof RESOLVE_LABEL;

export function ApplicationAction({ item, onChanged }: { item: ActionItem; onChanged: () => void }) {
  const { busy, error, run } = useBusy();
  const kind = item.kind as Resolvable;

  async function resolve() {
    const done =
      kind === "employer_activity"
        ? api.post(`/action-center/applications/${item.application_id}/handled`)
        : api.patch(`/applications/${item.application_id}/status`, { status: "waiting" });
    if (await run(() => done)) onChanged();
  }

  return (
    <ActionCard item={item}>
      <OpenJobLink url={item.url} />
      <button className="primary" disabled={busy} onClick={resolve}>
        {RESOLVE_LABEL[kind]}
      </button>
      <ErrorNote message={error} />
    </ActionCard>
  );
}
