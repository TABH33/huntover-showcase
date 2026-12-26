import { screen } from "@testing-library/react";

import { api } from "../src/api/client";
import { TodayPage } from "../src/pages/TodayPage";
import { mockApi, renderAt } from "./helpers";

test("two components asking for the same path at once share one request", async () => {
  const calls = mockApi({ "GET /thing": { ok: true } });

  await Promise.all([api.get("/thing"), api.get("/thing")]);

  expect(calls.filter((call) => call.path === "/thing")).toHaveLength(1);
});

test("a write clears shared reads so the next read is fresh", async () => {
  const calls = mockApi({ "GET /thing": { ok: true }, "POST /thing": { ok: true } });

  const first = api.get("/thing");
  await api.post("/thing");
  await Promise.all([first, api.get("/thing")]);

  expect(calls.filter((call) => call.method === "GET")).toHaveLength(2);
});

test("Today shows skeletons, not the empty queue, until the data arrives", async () => {
  mockApi({});
  vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));

  renderAt(<TodayPage />);

  expect(screen.getByRole("status", { name: "Loading the numbers" })).toBeInTheDocument();
  expect(screen.getByRole("status", { name: "Loading the queue" })).toBeInTheDocument();
  expect(screen.queryByText("Nothing is waiting for you.")).toBeNull();
});

test("Today asks for each endpoint once per load", async () => {
  const calls = mockApi({
    "GET /analytics/today": { applied_today: 0, daily_target: 15, applied_this_week: 0, applied_last_week: 0, week_change_ready: false, imported_total: 0, applied_30_days: 0, replies_30_days: 0, response_rate: null, per_day: [], pipeline: { jobs_found: 0, fit_50_plus: 0, fit_60_plus: 0, applied: 0, replied: 0, interviews: 0 }, next_run: "20:00", interviews_and_assessments: 0, next_due_company: "", next_due_on: null },
    "GET /action-center": [],
    "GET /outbox/summary": { enabled: false, can_send: false, pending_approval: 0, queued: 0, sent: 0, bounced: 0, sent_today: 0, daily_cap: 10, preview: true },
    "GET /resolver/summary": { checked: 0, full_ads: 0, application_emails: 0, portal_only: 0 },
    "GET /profile": { full_name: "Sam Example" },
    "GET /autopilot": { paused: false, paused_at: null },
  });

  renderAt(<TodayPage />);
  await screen.findByText("Nothing is waiting for you.");

  const gets = calls.filter((call) => call.method === "GET").map((call) => call.path);
  expect(new Set(gets).size).toBe(gets.length);
});
