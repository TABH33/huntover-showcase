import { api } from "../api/client";
import { useBusy } from "../hooks/useBusy";
import { ErrorNote } from "./ErrorNote";

interface Props {
  jobId: number;
  pinned: boolean;
  onChanged: () => void;
}

export function PinButton({ jobId, pinned, onChanged }: Props) {
  const { busy, error, run } = useBusy();

  async function toggle() {
    const changed = await run(async () => {
      await (pinned ? api.delete(`/jobs/${jobId}/pin`) : api.put(`/jobs/${jobId}/pin`, undefined));
    });
    if (changed) onChanged();
  }

  return (
    <>
      <button className="compact" disabled={busy} onClick={toggle}>
        {pinned ? "Unpin" : "Pin to top"}
      </button>
      <ErrorNote message={error} />
    </>
  );
}
