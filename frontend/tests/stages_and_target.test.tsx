import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { countdownLabel, replyText } from "../src/components/format";
import { ActionCenterPage } from "../src/pages/ActionCenterPage";
import { ApplicationsPage } from "../src/pages/ApplicationsPage";
import { TodayPage } from "../src/pages/TodayPage";
import { UsagePage } from "../src/pages/UsagePage";
import { baseItem, mockApi, renderAt } from "./helpers";

const assessment = {
  ...baseItem,
  key: "s",
  kind: "assessment",
  title: "Graduate Software Engineer",
  company: "Zentra",
  job_id: null,
  application_id: 7,
  score: null,
  due_on: "2999-12-30",
  url: "https://assess.example/start",
  reason: "Complete the assessment before the deadline, then mark it done.",
};

test("the countdown names days left, today and overdue", () => {
  const now = new Date("2026-12-24T10:00:00");

  expect(countdownLabel("2026-12-30", now)).toBe("6 days left");
  expect(countdownLabel("2026-12-25", now)).toBe("1 day left");
  expect(countdownLabel("2026-12-24", now)).toBe("Due today");
  expect(countdownLabel("2026-12-22", now)).toBe("Overdue by 2 days");
  expect(countdownLabel(null, now)).toBe("");
});

test("an assessment card offers start, a countdown and mark done, never mark applied", async () => {
  const calls = mockApi({
    "GET /action-center": [assessment],
    "PATCH /applications/7/status": { id: 7 },
  });
  renderAt(<ActionCenterPage />);

  const start = await screen.findByRole("link", { name: "Start assessment" });
  expect(start).toHaveAttribute("href", "https://assess.example/start");
  expect(screen.getByRole("timer")).toHaveTextContent(/days left/);
  expect(screen.queryByRole("button", { name: /Mark as applied/ })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Mark assessment done" }));

  await waitFor(() =>
    expect(calls.find((call) => call.path === "/applications/7/status")?.body).toEqual({ status: "waiting" }),
  );
});

test("an existing application never offers mark as applied", async () => {
  mockApi({ "GET /action-center": [{ ...baseItem, kind: "needs_action", job_id: null, application_id: 3 }] });
  renderAt(<ActionCenterPage />);

  expect(await screen.findByRole("button", { name: "Mark done" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /applied/i })).toBeNull();
});

test("employer activity shows the latest message from the employer", async () => {
  mockApi({
    "GET /action-center": [
      {
        ...baseItem,
        kind: "employer_activity",
        job_id: null,
        application_id: 2,
        blocks: [{ label: "Latest message from sam@acme.example, 24 Dec", text: "Thanks for applying.\nWe will call." }],
      },
    ],
  });
  renderAt(<ActionCenterPage />);

  expect(await screen.findByText("Latest message from sam@acme.example, 24 Dec")).toBeInTheDocument();
  expect(screen.getByText(/We will call/)).toBeInTheDocument();
});

const digest = {
  generated_at: "2026-12-24T00:00:00Z",
  new_top_jobs: [],
  top_jobs: [
    { ...baseItem, id: 11, fit_score: 70, thin_ad: true, application: null, fit_reasons: [], location: "", salary: "" },
    { ...baseItem, id: 12, title: "Full Ad Role", fit_score: 85, thin_ad: false, application: null, fit_reasons: [], location: "", salary: "" },
  ],
  waiting: { total: 2, by_kind: { ready_to_apply: 3, quick_apply: 5 } },
  replies: [],
  usage: { calls_today: 0, call_cap: 20, tokens_today: 0, token_cap: 200000, month_cost_aud: 0, month_budget_aud: 10, paused_until: null, resumes_at: null },
  daily_target: { target: 15, applied_today: 4, min_fit_score: 70, eligible_jobs: 9 },
};

test("Today shows the daily target once, with ready and quick-apply counts", async () => {
  mockApi({ "GET /digest": digest });
  renderAt(<TodayPage />);

  const card = await screen.findByLabelText("Daily target");
  expect(within(card).getAllByText(/4 \/ 15/)).toHaveLength(1);
  expect(within(card).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "27");
  expect(within(card).getByText(/\d+ ready to apply · \d+ quick-apply \(title-based\)/)).toBeInTheDocument();
});

test("Today rows link to the job and never offer to paste an ad", async () => {
  mockApi({ "GET /digest": digest });
  renderAt(<TodayPage />);

  const links = await screen.findAllByRole("link", { name: /Junior|Engineer|Developer|Analyst/ });
  expect(links[0]).toHaveAttribute("href", expect.stringMatching(/^\/jobs\/\d+$/));
  expect(screen.queryByRole("button", { name: "Paste the ad" })).toBeNull();
});

test("a reply shows stage-specific text with the countdown", () => {
  const now = new Date("2026-12-24T09:00:00");
  expect(replyText("assessment", "2026-12-30", now)).toBe("Assessment due 30 Dec \u00b7 6 days left");
  expect(replyText("needs_action", null, now)).toBe("Employer replied");
});

test("an over-cap usage bar turns red and says premium is paused", async () => {
  mockApi({
    "GET /usage": {
      caps: { premium_calls_per_day: 20, premium_tokens_per_day: 200000, monthly_budget_aud: 10 },
      today: { calls: 19, tokens: 254298, cost_aud: 1, cache_read_tokens: 0 },
      this_month: { calls: 19, tokens: 254298, cost_aud: 1, cache_read_tokens: 0 },
      paused_until: null,
      resumes_at: "2026-12-25T08:30:00Z",
      premium_mode: "api_key",
    },
  });
  const { container } = renderAt(<UsagePage />);

  expect(await screen.findByRole("alert")).toHaveTextContent(/Premium paused until .*, using local/);
  expect(container.querySelectorAll(".stack.over")).toHaveLength(1);
});

test("a stage can be changed with a due date and link from the applications list", async () => {
  const application = {
    id: 5, job_id: 1, title: "Graduate Engineer", company: "Zentra", url: "", status: "applied", next_step: "",
    contact_email: "", follow_up_on: null, applied_at: "2026-12-20T00:00:00Z", employer_activity_at: null,
    activity_sender: "", activity_excerpt: "", due_on: null, action_url: "",
  };
  const calls = mockApi({
    "GET /applications": [application],
    "GET /applications/5/history": [],
    "PATCH /applications/5/status": application,
    "PATCH /applications/5": application,
  });
  renderAt(<ApplicationsPage />);

  await userEvent.click(await screen.findByRole("button", { name: "Details" }));
  await userEvent.selectOptions(screen.getByLabelText("Stage"), "assessment");
  await userEvent.type(screen.getByLabelText("Link (assessment, interview or offer)"), "https://assess.example");
  await userEvent.click(screen.getByRole("button", { name: "Save stage" }));

  await waitFor(() => expect(calls.some((call) => call.method === "PATCH" && call.path === "/applications/5")).toBe(true));
  expect(calls.find((call) => call.path === "/applications/5/status")?.body).toEqual({ status: "assessment" });
});

test("in subscription mode the money figure is labelled as an estimate, not a bar", async () => {
  mockApi({
    "GET /usage": {
      caps: { premium_calls_per_day: 20, premium_tokens_per_day: 200000, monthly_budget_aud: 10 },
      today: { calls: 1, tokens: 10, cost_aud: 1, cache_read_tokens: 0 },
      this_month: { calls: 1, tokens: 10, cost_aud: 1.83, cache_read_tokens: 0 },
      paused_until: null,
      resumes_at: null,
      premium_mode: "subscription",
    },
  });
  renderAt(<UsagePage />);

  expect(await screen.findByText(/API-equivalent cost \(estimate, not billed/)).toBeInTheDocument();
  expect(screen.queryByText("Spend this month (AUD)")).not.toBeInTheDocument();
});
