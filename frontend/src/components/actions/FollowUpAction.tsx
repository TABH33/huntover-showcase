import { api } from "../../api/client";
import type { ActionItem } from "../../api/types";
import { useBusy } from "../../hooks/useBusy";
import { ActionCard } from "../ActionCard";
import { ErrorNote } from "../ErrorNote";

export function FollowUpAction({ item, onChanged }: { item: ActionItem; onChanged: () => void }) {
  const { busy, error, run } = useBusy();

  async function close(outcome: "sent" | "dismiss") {
    if (await run(() => api.post(`/follow-ups/${item.follow_up_id}/${outcome}`))) onChanged();
  }

  return (
    <ActionCard item={item}>
      <button className="primary" disabled={busy} onClick={() => close("sent")}>
        I sent it
      </button>
      <button disabled={busy} onClick={() => close("dismiss")}>
        Dismiss
      </button>
      <ErrorNote message={error} />
    </ActionCard>
  );
}
