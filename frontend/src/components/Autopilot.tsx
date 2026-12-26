import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { api } from "../api/client";
import type { AutopilotStatus } from "../api/types";
import { useBusy } from "../hooks/useBusy";

const REFRESH_MILLISECONDS = 15_000;

interface AutopilotValue {
  status: AutopilotStatus | null;
  busy: boolean;
  error: string;
  toggle: () => void;
}

const AutopilotContext = createContext<AutopilotValue>({ status: null, busy: false, error: "", toggle: () => {} });

export function AutopilotProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AutopilotStatus | null>(null);
  const { busy, error, run } = useBusy();

  const refresh = useCallback(() => {
    api.get<AutopilotStatus>("/autopilot").then(setStatus).catch(() => setStatus(null));
  }, []);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, REFRESH_MILLISECONDS);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const toggle = () => {
    if (!status) return;
    void run(async () => setStatus(await api.post<AutopilotStatus>(status.paused ? "/autopilot/resume" : "/autopilot/pause")));
  };

  return <AutopilotContext.Provider value={{ status, busy, error, toggle }}>{children}</AutopilotContext.Provider>;
}

export function useAutopilot(): AutopilotValue {
  return useContext(AutopilotContext);
}

export function AutopilotToggle({ className = "compact" }: { className?: string }) {
  const { status, busy, toggle } = useAutopilot();
  if (!status) return null;
  return (
    <button className={className} onClick={toggle} disabled={busy}>
      {status.paused ? "Resume autopilot" : "Pause autopilot"}
    </button>
  );
}
