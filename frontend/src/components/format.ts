export function formatDate(value: string | null): string {
  return value ? new Date(value).toLocaleDateString("en-AU", { day: "numeric", month: "short" }) : "–";
}

export function formatDateTime(value: string): string {
  return new Date(value).toLocaleString("en-AU", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

export function percent(used: number, cap: number): number {
  return cap > 0 ? Math.min(100, Math.round((used / cap) * 100)) : 0;
}

const DAY_MS = 24 * 60 * 60 * 1000;

export function countdownLabel(dueOn: string | null, now: Date = new Date()): string {
  if (!dueOn) return "";
  const due = new Date(`${dueOn}T00:00:00`);
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const days = Math.round((due.getTime() - today.getTime()) / DAY_MS);
  if (days < 0) return `Overdue by ${-days} day${days === -1 ? "" : "s"}`;
  if (days === 0) return "Due today";
  return `${days} day${days === 1 ? "" : "s"} left`;
}

const STAGE_LABELS: Record<string, string> = { assessment: "Assessment", interview: "Interview", offer: "Offer" };

export function replyText(status: string, dueOn: string | null | undefined, now: Date = new Date()): string {
  const stage = STAGE_LABELS[status];
  if (stage && dueOn) {
    const when = new Date(`${dueOn}T00:00:00`).toLocaleDateString("en-AU", { day: "numeric", month: "short" });
    return `${stage} due ${when} \u00b7 ${countdownLabel(dueOn, now).toLowerCase()}`;
  }
  if (stage) return `${stage} stage`;
  if (status === "needs_action") return "Employer replied";
  return status.replace("_", " ");
}

/** The API sends rates already as percentages (14.6 means 14.6%). */
export function percentLabel(rate: number | null): string {
  return rate === null ? "–" : `${rate.toFixed(1).replace(/\.0$/, "")}%`;
}

export function greeting(now: Date = new Date()): string {
  const hour = now.getHours();
  if (hour < 12) return "Good morning";
  return hour < 18 ? "Good afternoon" : "Good evening";
}

export function sourceName(source: string, atsKind: string): string {
  const key = (source ?? "").toLowerCase();
  if (key.startsWith("seek")) return "SEEK";
  if (key.startsWith("indeed")) return "Indeed";
  if (key.startsWith("linkedin")) return "LinkedIn";
  if (atsKind) return atsKind.charAt(0).toUpperCase() + atsKind.slice(1);
  return "Company site";
}

export function fitTone(score: number | null): "high" | "good" | "fair" {
  if ((score ?? 0) >= 80) return "high";
  return (score ?? 0) >= 60 ? "good" : "fair";
}
