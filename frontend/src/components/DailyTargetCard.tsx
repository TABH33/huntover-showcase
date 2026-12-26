import type { Digest, OutboxSummary } from "../api/types";
import { UsageBar } from "./UsageBar";

interface Props {
  target: Digest["daily_target"];
  waiting: Record<string, number>;
  outbox: OutboxSummary | null;
}

export interface TargetSplit {
  email: number;
  ready: number;
  quick: number;
  expected: number;
  gap: number;
}

export function splitTarget(
  target: Digest["daily_target"],
  waiting: Record<string, number>,
  outbox: OutboxSummary | null,
): TargetSplit {
  const room = outbox ? Math.max(0, outbox.daily_cap - outbox.sent_today) : 0;
  const email = outbox?.enabled ? Math.min(room, outbox.queued + outbox.pending_approval) : 0;
  const ready = waiting.ready_to_apply ?? 0;
  const quick = waiting.quick_apply ?? 0;
  const open = Math.max(0, target.target - target.applied_today);
  const expected = Math.min(open, email + ready + quick);
  return { email, ready, quick, expected, gap: open - expected };
}

export function DailyTargetCard({ target, waiting, outbox }: Props) {
  const split = splitTarget(target, waiting, outbox);
  return (
    <div className="card tile stack" aria-label="Daily target">
      <p className="muted small">Daily target</p>
      <p className="figure">
        {target.applied_today} / {target.target} <span className="muted small">today</span>
      </p>
      <UsageBar label="Applications today" used={target.applied_today} cap={target.target} hideNumbers />
      <p className="muted small">
        {split.ready} ready to apply · {split.quick} quick-apply (title-based)
      </p>
      <p className="small" aria-label="Expected split">
        Expected: {split.email} auto email · {split.ready} ready to apply · {split.quick} quick apply
      </p>
      <p className="muted small">
        {split.gap > 0 ? `Gap: ${split.gap} short of the target` : "On track for the target"}
        {outbox?.enabled && outbox.preview && split.email > 0 ? " · emails wait for your approval this week" : ""}
      </p>
    </div>
  );
}
