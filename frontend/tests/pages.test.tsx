import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { AnswersPage } from "../src/pages/AnswersPage";
import { TodayPage } from "../src/pages/TodayPage";
import { UsagePage } from "../src/pages/UsagePage";
import { baseItem, mockApi, renderAt } from "./helpers";

const job = { ...baseItem, id: 5, fit_score: 85, thin_ad: false, fit_reasons: [], application: null, location: "Sydney", salary: "" };

const todayStats = {
  applied_today: 4,
  daily_target: 15,
  applied_this_week: 5,
  applied_last_week: 10,
  week_change_ready: true,
  imported_total: 0,
  applied_30_days: 48,
  replies_30_days: 7,
  response_rate: 14.6,
  per_day: [{ day: "2026-12-24", count: 3 }, { day: "2026-12-25", count: 4 }],
  pipeline: { jobs_found: 1300, fit_50_plus: 90, fit_60_plus: 60, applied: 48, replied: 7, interviews: 2 },
  next_run: "20:00",
  interviews_and_assessments: 2,
  next_due_company: "Acme",
  next_due_on: "2026-12-30",
};

test("the Today page shows KPIs, top matches, the needs-you queue, replies and usage", async () => {
  mockApi({
    "GET /analytics/today": todayStats,
    "GET /profile": { full_name: "Sam Example" },
    "GET /action-center": [{ ...baseItem, key: "a", kind: "assessment", company: "Acme", due_on: "2026-12-30" }],
    "GET /digest": {
      generated_at: "2026-12-24T00:00:00Z",
      new_top_jobs: [job],
      top_jobs: [job],
      waiting: { total: 7, by_kind: {} },
      replies: [{ application_id: 1, title: "Dev", company: "Acme", status: "interview", note: "", received_at: "2026-12-24T01:00:00Z" }],
      usage: { calls_today: 2, call_cap: 20, tokens_today: 1500, token_cap: 200000, month_cost_aud: 0.4, month_budget_aud: 10, paused_until: null, resumes_at: null },
      daily_target: { target: 15, applied_today: 0, min_fit_score: 70, eligible_jobs: 0 },
    },
  });

  renderAt(<TodayPage />);

  expect(await screen.findByRole("heading", { level: 1, name: /, Sam$/ })).toBeInTheDocument();
  expect(await screen.findByText("14.6%")).toBeInTheDocument();
  expect(screen.getByText("-50% vs last week")).toBeInTheDocument();
  expect(screen.getByText("Next: Acme, 30 Dec")).toBeInTheDocument();
  expect(screen.getByRole("progressbar", { name: "Applied today" })).toHaveAttribute("aria-valuenow", "27");
  expect(screen.getByRole("progressbar", { name: "Tokens" })).toHaveAttribute("aria-valuenow", "1");
  expect(screen.getByLabelText(/Applications per day/)).toBeInTheDocument();
  expect(screen.getByText("Fit 60+")).toBeInTheDocument();
  expect(screen.getByText("Acme: Junior Developer")).toBeInTheDocument();
});

test("the Usage page warns when premium is paused", async () => {
  mockApi({
    "GET /usage": {
      caps: { premium_calls_per_day: 20, premium_tokens_per_day: 200000, monthly_budget_aud: 10 },
      today: { calls: 20, tokens: 1000, cost_aud: 1, cache_read_tokens: 5 },
      this_month: { calls: 20, tokens: 1000, cost_aud: 1, cache_read_tokens: 5 },
      paused_until: "2026-12-25T00:00:00Z",
      resumes_at: null,
    },
  });

  renderAt(<UsagePage />);

  expect(await screen.findByText(/Premium paused until .*, using local/)).toBeInTheDocument();
  expect(screen.getByRole("progressbar", { name: "Calls in the last 24 hours" })).toHaveAttribute("aria-valuenow", "100");
});

test("the Usage page shows tokens per letter for the last letter run", async () => {
  mockApi({
    "GET /usage": {
      caps: { premium_calls_per_day: 20, premium_tokens_per_day: 200000, monthly_budget_aud: 10 },
      today: { calls: 3, tokens: 9000, cost_aud: 1, cache_read_tokens: 0 },
      this_month: { calls: 3, tokens: 9000, cost_aud: 1, cache_read_tokens: 0 },
      paused_until: null,
      resumes_at: null,
    },
    "GET /usage/letters": { started_at: "2026-12-25T01:00:00Z", batch_size: 1, calls: 3, tokens: 9000, letters: 3, tokens_per_letter: 3000 },
  });

  renderAt(<UsagePage />);

  expect(await screen.findByText(/tokens per letter/)).toBeInTheDocument();
  expect(screen.getByText(/tokens per letter/)).toHaveTextContent(/3.?000/);
  expect(screen.getByText("One letter per call")).toBeInTheDocument();
});

const PROFILE_ANSWER = { field: "has_full_work_rights", question: "Do you have the right to work in Australia?", answer: "Yes", kind: "choice" };

test("a typed answer is saved without asking for a suggestion", async () => {
  const calls = mockApi({
    "GET /answers": { from_profile: [PROFILE_ANSWER], saved: [], unanswered: [] },
    "POST /answers": { id: 1 },
  });
  renderAt(<AnswersPage />);

  await screen.findByText("Yes");
  await userEvent.type(screen.getByPlaceholderText("What is your notice period?"), "When can you start?");
  await userEvent.type(screen.getByLabelText("Your answer"), "Immediately.");
  await userEvent.click(screen.getByRole("button", { name: "Save answer" }));

  await screen.findByText("Nothing saved yet.");
  expect(calls.find((call) => call.method === "POST" && call.path === "/answers")?.body).toEqual({ question: "When can you start?", answer: "Immediately." });
});

test("a suggestion fills the same answer box for editing", async () => {
  mockApi({
    "GET /answers": { from_profile: [], saved: [], unanswered: [] },
    "POST /answers/suggest": { question: "When can you start?", topic: "availability", answer: "In two weeks.", source: "adapted", needs_review: true, reason: "" },
  });
  renderAt(<AnswersPage />);

  await userEvent.type(await screen.findByPlaceholderText("What is your notice period?"), "When can you start?");
  await userEvent.click(screen.getByRole("button", { name: "Suggest" }));

  await waitFor(() => expect(screen.getByLabelText("Your answer")).toHaveValue("In two weeks."));
});

test("common questions show as empty cards until answered", async () => {
  mockApi({ "GET /answers": { from_profile: [], saved: [], unanswered: ["What are your salary expectations?"] } });
  renderAt(<AnswersPage />);

  expect(await screen.findByText("What are your salary expectations?")).toBeInTheDocument();
  expect(screen.getByText("Not answered yet")).toBeInTheDocument();
});

test("a saved answer can be edited and shows when it was last used", async () => {
  const saved = { id: 3, topic: "availability", question: "Notice period?", answer: "Two weeks", updated_at: "2026-12-20T00:00:00Z", last_used_at: null };
  const calls = mockApi({
    "GET /answers": { from_profile: [], saved: [saved], unanswered: [] },
    "PUT /answers/3": { ...saved, answer: "Immediately" },
  });
  renderAt(<AnswersPage />);

  expect(await screen.findByText("Not used yet")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Edit Notice period?" }));
  const boxes = screen.getAllByLabelText("Your answer");
  await userEvent.clear(boxes[boxes.length - 1]);
  await userEvent.type(boxes[boxes.length - 1], "Immediately");
  await userEvent.click(screen.getAllByRole("button", { name: "Save answer" }).at(-1)!);

  await waitFor(() => expect(calls.find((call) => call.method === "PUT")?.body).toEqual({ answer: "Immediately" }));
});

test("a profile answer is edited here and written back", async () => {
  const calls = mockApi({
    "GET /answers": { from_profile: [PROFILE_ANSWER], saved: [], unanswered: [] },
    "PUT /answers/profile/has_full_work_rights": { ...PROFILE_ANSWER, answer: "No" },
  });
  renderAt(<AnswersPage />);

  await userEvent.click(await screen.findByRole("button", { name: `Edit ${PROFILE_ANSWER.question}` }));
  await userEvent.selectOptions(screen.getByLabelText(PROFILE_ANSWER.question), "No");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));

  await waitFor(() => expect(calls.find((call) => call.method === "PUT")?.body).toEqual({ answer: "No" }));
});

test("Today hides the week change until there are two weeks of live data and says what was imported", async () => {
  mockApi({
    "GET /analytics/today": { ...todayStats, week_change_ready: false, imported_total: 41, per_day: [{ day: "2026-12-24", count: 3, imported: 5 }] },
    "GET /profile": { full_name: "Sam Example" },
    "GET /action-center": [],
  });

  renderAt(<TodayPage />);

  expect(await screen.findByText("41 imported from history not counted")).toBeInTheDocument();
  expect(screen.queryByText(/vs last week/)).toBeNull();
  expect(screen.getByText(/Imported from history \(41\)/)).toBeInTheDocument();
});
