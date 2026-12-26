import { useAutopilot } from "./Autopilot";
import { ErrorNote } from "./ErrorNote";
import { formatDateTime } from "./format";

export function AutopilotBar() {
  const { status, error } = useAutopilot();
  if (!status) return null;

  return (
    <>
      <ErrorNote message={error} />
      {status.paused && (
        <div className="paused-banner" role="status">
          <strong>Paused</strong>
          <span>
            {status.paused_at ? `since ${formatDateTime(status.paused_at)}. ` : ""}
            Nothing runs on its own until you resume: no daily run, letters, employer checks or sent emails.
          </span>
        </div>
      )}
    </>
  );
}
