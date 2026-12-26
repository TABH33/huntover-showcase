import { api } from "../../api/client";
import type { ActionItem } from "../../api/types";
import { useBusy } from "../../hooks/useBusy";
import { ActionCard } from "../ActionCard";
import { ErrorNote } from "../ErrorNote";

export function ReviewAction({ item, onChanged }: { item: ActionItem; onChanged: () => void }) {
  const { busy, error, run } = useBusy();

  async function resolve(outcome: "track" | "dismiss") {
    if (await run(() => api.post(`/action-center/review/${item.review_id}/${outcome}`))) onChanged();
  }

  return (
    <ActionCard item={item}>
      <button className="primary" disabled={busy} onClick={() => resolve("track")}>
        Track as application
      </button>
      <button disabled={busy} onClick={() => resolve("dismiss")}>
        Dismiss
      </button>
      <ErrorNote message={error} />
    </ActionCard>
  );
}
