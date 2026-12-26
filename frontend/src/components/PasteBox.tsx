import { useState } from "react";

import { api } from "../api/client";
import type { PasteAdResult } from "../api/types";
import { useBusy } from "../hooks/useBusy";
import { ErrorNote } from "./ErrorNote";

interface Props {
  jobId: number;
  onSaved: () => void;
}

export function PasteBox({ jobId, onSaved }: Props) {
  const [ad, setAd] = useState("");
  const [result, setResult] = useState<PasteAdResult | null>(null);
  const { busy, error, run } = useBusy();

  async function save() {
    const saved = await run(async () => {
      setResult(await api.post<PasteAdResult>(`/action-center/jobs/${jobId}/ad`, { description: ad }));
    });
    if (saved) onSaved();
  }

  return (
    <div className="stack" style={{ width: "100%" }}>
      <label>
        <span className="small muted">Full job ad</span>
        <textarea className="paste" value={ad} onChange={(event) => setAd(event.target.value)} placeholder="Paste the full ad here" />
      </label>
      <div className="row">
        <button className="primary" disabled={busy || ad.trim().length === 0} onClick={save}>
          {busy ? "Scoring and writing…" : "Save ad and continue"}
        </button>
      </div>
      <ErrorNote message={error} />
      {result && <PasteOutcome result={result} />}
    </div>
  );
}

function PasteOutcome({ result }: { result: PasteAdResult }) {
  if (!result.qualifies) {
    return <p role="status">Scored {result.fit.score}: below the threshold, so no letter was written.</p>;
  }
  if (result.problem) {
    return <p className="error" role="alert">Scored {result.fit.score}, but the letter failed: {result.problem}</p>;
  }
  return <p role="status">Scored {result.fit.score}. The cover letter is ready under "Ready to apply".</p>;
}
