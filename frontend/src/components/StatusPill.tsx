const LABELS: Record<string, string> = { needs_action: "needs action" };

export function StatusPill({ status }: { status: string }) {
  return <span className={`pill ${status}`}>{LABELS[status] ?? status}</span>;
}
