import { useState } from "react";

export function useBusy() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  /** Resolves true when the task finished without throwing, even if the reply had no body (204). */
  async function run(task: () => Promise<unknown>): Promise<boolean> {
    setBusy(true);
    setError("");
    try {
      await task();
      return true;
    } catch (failure) {
      setError((failure as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  return { busy, error, run };
}
