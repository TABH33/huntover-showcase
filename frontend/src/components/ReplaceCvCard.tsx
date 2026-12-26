import { useRef } from "react";

import { useBusy } from "../hooks/useBusy";
import { ErrorNote } from "./ErrorNote";

export function ReplaceCvCard() {
  const input = useRef<HTMLInputElement>(null);
  const { busy, error, run } = useBusy();

  async function upload(file: File) {
    const form = new FormData();
    form.append("file", file);
    const response = await fetch("/api/profile/cv", { method: "POST", body: form });
    if (!response.ok) {
      const body = await response.json().catch(() => ({ detail: response.statusText }));
      throw new Error(typeof body.detail === "string" ? body.detail : response.statusText);
    }
    window.dispatchEvent(new Event("huntover:task-started"));
  }

  return (
    <div className="card stack">
      <p className="muted small">
        Replaces the CV used for every application email and re-reads your skills. The old file is
        kept as the previous version. Reading takes a few minutes; progress shows at the top.
      </p>
      <input
        ref={input}
        type="file"
        accept=".pdf,.docx,.txt,.md"
        aria-label="New CV file"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) void run(() => upload(file));
          event.target.value = "";
        }}
        disabled={busy}
      />
      <ErrorNote message={error} />
    </div>
  );
}
