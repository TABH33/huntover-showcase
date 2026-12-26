import { describe, expect, it } from "vitest";

import { splitTarget } from "../src/components/DailyTargetCard";
import type { OutboxSummary } from "../src/api/types";

const target = { target: 15, applied_today: 3 } as never;
const outbox = (over: Partial<OutboxSummary>): OutboxSummary => ({
  enabled: true,
  can_send: true,
  pending_approval: 0,
  queued: 0,
  sent: 0,
  bounced: 0,
  sent_today: 0,
  daily_cap: 10,
  preview: false,
  ...over,
});

describe("splitTarget", () => {
  it("adds emails, ready cards and quick-apply cards and shows the gap", () => {
    const split = splitTarget(target, { ready_to_apply: 4, quick_apply: 2 }, outbox({ queued: 1, pending_approval: 2 }));

    expect(split).toMatchObject({ email: 3, ready: 4, quick: 2, expected: 9, gap: 3 });
  });

  it("never expects more emails than the daily cap leaves room for", () => {
    const split = splitTarget(target, {}, outbox({ queued: 20, sent_today: 8 }));

    expect(split.email).toBe(2);
  });

  it("expects no emails while sending is off", () => {
    expect(splitTarget(target, {}, outbox({ enabled: false, queued: 5 })).email).toBe(0);
  });

  it("is on track when the open work covers what is left of the target", () => {
    expect(splitTarget(target, { ready_to_apply: 20 }, outbox({})).gap).toBe(0);
  });
});
