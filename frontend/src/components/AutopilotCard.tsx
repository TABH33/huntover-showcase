import { api } from "../api/client";
import type { TodayStats } from "../api/types";
import { useResource } from "../hooks/useResource";
import { useAutopilot } from "./Autopilot";

export function AutopilotCard() {
  const { status, busy, toggle } = useAutopilot();
  const today = useResource(() => api.get<TodayStats>("/analytics/today"));
  if (!status) return null;

  return (
    <div className="autopilot-card">
      <strong className={status.paused ? "paused" : "running"}>
        Autopilot {status.paused ? "paused" : "running"}
      </strong>
      {today.data && !status.paused && <span>Next pipeline run {today.data.next_run}</span>}
      <button className="quiet-link" onClick={toggle} disabled={busy} aria-label={status.paused ? "Resume autopilot" : "Pause autopilot"}>
        {status.paused ? "Resume" : "Pause"}
      </button>
    </div>
  );
}
