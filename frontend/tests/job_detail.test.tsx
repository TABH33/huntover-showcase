import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";

import { JobDetailPage } from "../src/pages/JobDetailPage";
import { mockApi, renderAt } from "./helpers";

const job = {
  id: 7,
  title: "Junior Developer",
  company: "Example Studio",
  url: "https://example.com/job/7",
  source: "seek_alert",
  location: "Sydney",
  salary: "",
  description: "short",
  fit_score: 70,
  model_score: 82,
  thin_ad: true,
  fit_reasons: ["Python matches your profile", "Title-only ads are capped at 70"],
  missing_skills: [],
  careers_url: "https://example.studio/careers",
  ats_kind: "lever",
  apply_email: "careers@example.studio",
  apply_email_source: "https://example.studio/careers",
  portal_only: false,
  resolver_status: "apply_email",
  resolver_checked_at: "2026-12-24T01:00:00Z",
  application: null,
};

function renderDetail() {
  return renderAt(
    <Routes>
      <Route path="/jobs/:jobId" element={<JobDetailPage />} />
    </Routes>,
    "/jobs/7",
  );
}

test("the detail page shows source, score reasons, resolver status and the title-based label", async () => {
  mockApi({
    "GET /jobs/7": job,
    "GET /jobs/7/cover-letters": [],
    "GET /jobs/7/research": null,
  });
  renderDetail();

  expect(await screen.findByText(/SEEK/)).toBeInTheDocument();
  expect(screen.getByText("Title-only ads are capped at 70")).toBeInTheDocument();
  expect(screen.getByText(/Application email: careers@example.studio/)).toBeInTheDocument();
  expect(screen.getByText(/Applicant tracking system: Lever/)).toBeInTheDocument();
  expect(screen.getAllByText("title-based").length).toBeGreaterThan(0);
  expect(screen.getByRole("link", { name: "Open job" })).toHaveAttribute("href", job.url);
});

test("the paste box is hidden behind the optional improve link", async () => {
  mockApi({ "GET /jobs/7": job, "GET /jobs/7/cover-letters": [], "GET /jobs/7/research": null });
  renderDetail();

  expect(screen.queryByPlaceholderText("Paste the full ad here")).toBeNull();
  await userEvent.click(await screen.findByRole("button", { name: "Improve with full ad (optional)" }));

  expect(screen.getByPlaceholderText("Paste the full ad here")).toBeInTheDocument();
});

test("a title-based job writes its letter through the title-based route", async () => {
  const calls = mockApi({
    "GET /jobs/7": job,
    "GET /jobs/7/cover-letters": [],
    "GET /jobs/7/research": null,
    "POST /jobs/7/title-based-letter": { id: 1 },
  });
  renderDetail();

  await userEvent.click(await screen.findByRole("button", { name: "Write letter" }));

  await waitFor(() => expect(calls.some((call) => call.path === "/jobs/7/title-based-letter")).toBe(true));
});

test("a job with a letter offers mark as applied and dismiss", async () => {
  const letter = { id: 1, version: 1, text: "Dear team", word_count: 2, flags: [], title_based: true };
  const calls = mockApi({
    "GET /jobs/7": job,
    "GET /jobs/7/cover-letters": [letter],
    "GET /jobs/7/research": null,
    "POST /action-center/jobs/7/applied": { id: 3 },
  });
  renderDetail();

  expect(await screen.findByText("Dear team")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Mark as applied" }));

  await waitFor(() => expect(calls.some((call) => call.path === "/action-center/jobs/7/applied")).toBe(true));
  expect(screen.getByRole("button", { name: "Dismiss" })).toBeInTheDocument();
});
