import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { AnalyticsPage } from "../src/pages/AnalyticsPage";
import { mockApi, renderAt } from "./helpers";

const overview = {
  range: "30d",
  start: "2026-11-26",
  end: "2026-12-25",
  applications: 48,
  per_day: [{ day: "2026-12-24", count: 3 }, { day: "2026-12-25", count: 4 }],
  replies: 7,
  response_rate: 14.6,
  median_days_to_reply: 10,
  hours_saved: 24,
  cumulative: [{ day: "2026-12-24", applied: 3, target: 15 }, { day: "2026-12-25", applied: 7, target: 30 }],
  channels: [
    { channel: "direct_email", label: "Direct email", applications: 10, replies: 3, response_rate: 30 },
    { channel: "seek", label: "SEEK", applications: 30, replies: 2, response_rate: 6.7 },
  ],
  fit_histogram: [{ label: "0–19", count: 5, worth_applying: false }, { label: "60–79", count: 9, worth_applying: true }],
  sources: [{ label: "SEEK alerts", count: 90, share: 0.9, companies: 40, title_only: 10 }, { label: "ATS boards", count: 10, share: 0.1, companies: 5, title_only: 0 }],
  insight: "SEEK alerts bring the most jobs.",
};

test("the Analytics page shows KPIs, channels, sources and the insight", async () => {
  mockApi({ "GET /analytics/overview?range=30d": overview, "GET /analytics/overview?range=all": overview });

  renderAt(<AnalyticsPage />);

  expect(await screen.findByText("14.6%")).toBeInTheDocument();
  expect(screen.getByText("24")).toBeInTheDocument();
  expect(screen.getByText("Direct email")).toBeInTheDocument();
  expect(screen.getByText("30%")).toBeInTheDocument();
  expect(screen.getByText("SEEK alerts bring the most jobs.")).toBeInTheDocument();
  expect(screen.getByLabelText("Jobs by fit score")).toBeInTheDocument();
});

test("choosing a range reloads the overview for that range", async () => {
  const calls = mockApi({ "GET /analytics/overview?range=30d": overview, "GET /analytics/overview?range=all": overview });
  renderAt(<AnalyticsPage />);
  await screen.findByText("14.6%");

  await userEvent.click(screen.getByRole("button", { name: "All time" }));

  expect(screen.getByRole("button", { name: "All time" })).toHaveAttribute("aria-pressed", "true");
  await screen.findByText("14.6%");
  expect(calls.some((call) => call.path.includes("range=all"))).toBe(true);
});
