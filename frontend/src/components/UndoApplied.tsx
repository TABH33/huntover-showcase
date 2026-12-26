import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";

import { api } from "../api/client";
import { useBusy } from "../hooks/useBusy";
import { ErrorNote } from "./ErrorNote";

export const UNDO_WINDOW_MS = 10_000;

interface Marked {
  jobId: number;
  title: string;
}

const AnnounceContext = createContext<(marked: Marked) => void>(() => undefined);

export function useAnnounceApplied() {
  return useContext(AnnounceContext);
}

export function UndoProvider({ onUndone, children }: { onUndone: () => void; children: ReactNode }) {
  const [marked, setMarked] = useState<Marked | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>();
  const { busy, error, run } = useBusy();

  useEffect(() => () => clearTimeout(timer.current), []);

  function announce(next: Marked) {
    clearTimeout(timer.current);
    setMarked(next);
    timer.current = setTimeout(() => setMarked(null), UNDO_WINDOW_MS);
  }

  async function undo() {
    if (!marked) return;
    const undone = await run(async () => {
      await api.delete(`/action-center/jobs/${marked.jobId}/applied`);
    });
    if (undone) {
      clearTimeout(timer.current);
      setMarked(null);
      onUndone();
    }
  }

  return (
    <AnnounceContext.Provider value={announce}>
      {children}
      {marked && (
        <div className="undo-bar" role="status">
          <span>
            Marked “{marked.title}” as applied.{" "}
            <button className="compact" disabled={busy} onClick={undo}>
              Undo
            </button>
          </span>
          <ErrorNote message={error} />
        </div>
      )}
    </AnnounceContext.Provider>
  );
}
