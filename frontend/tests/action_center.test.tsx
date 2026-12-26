import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ActionCenterPage } from "../src/pages/ActionCenterPage";
import { baseItem, mockApi, renderAt } from "./helpers";

const activity = { ...baseItem, key: "a", kind: "employer_activity", title: "Dev", job_id: null, application_id: 4, reason: "Reply to Sam" };
const ready = {
  ...baseItem,
  key: "r",
  kind: "ready_to_apply",
  letter_ready: true,
  pinned: false,
  assist_url: "",
  blocks: [{ label: "Cover letter (version 1)", text: "Dear team" }],
  downloads: [{ label: "Cover letter (.docx)", url: "/jobs/1/cover-letter/file" }],
};

test("items are grouped into sections with employer activity first", async () => {
  mockApi({ "GET /action-center": [baseItem, ready, activity] });

  renderAt(<ActionCenterPage />);

  const headings = (await screen.findAllByRole("heading", { level: 2 })).map((node) => node.textContent);
  expect(headings).toEqual(["Employer activity (1)", "Ready to apply (1)", "Quick apply (title-based) (1)"]);
});

test("an empty queue says nothing is waiting", async () => {
  mockApi({ "GET /action-center": [] });

  renderAt(<ActionCenterPage />);

  expect(await screen.findByText(/Nothing is waiting/)).toBeInTheDocument();
});

test("a ready item offers the letter, the word file and a mark-as-applied button", async () => {
  const calls = mockApi({
    "GET /action-center": [ready],
    "POST /action-center/jobs/1/applied": { id: 9 },
  });
  renderAt(<ActionCenterPage />);

  expect(await screen.findByText("Dear team")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Cover letter (.docx)" })).toHaveAttribute("href", "/api/jobs/1/cover-letter/file");
  expect(screen.getByRole("link", { name: "Open job" })).toHaveAttribute("target", "_blank");
  await userEvent.click(screen.getByRole("button", { name: "Mark as applied" }));

  await waitFor(() => expect(calls.some((call) => call.path === "/action-center/jobs/1/applied")).toBe(true));
});

test("a qualified job without a letter offers to write one and can still be marked applied", async () => {
  mockApi({ "GET /action-center": [{ ...ready, letter_ready: false, blocks: [], downloads: [] }] });

  renderAt(<ActionCenterPage />);

  expect(await screen.findByRole("button", { name: "Write cover letter" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Mark as applied" })).toBeInTheDocument();
});

test("a quick-apply card offers the title-based letter and no paste box", async () => {
  mockApi({ "GET /action-center": [{ ...baseItem, letter_ready: true, blocks: [{ label: "Cover letter (version 1)", text: "Dear team" }] }] });

  renderAt(<ActionCenterPage />);

  expect(await screen.findByText("Dear team")).toBeInTheDocument();
  expect(screen.getAllByText(/title-based/).length).toBeGreaterThan(0);
  expect(screen.queryByPlaceholderText("Paste the full ad here")).toBeNull();
  expect(screen.queryByRole("button", { name: /Paste the ad/ })).toBeNull();
});

test("a follow-up draft can be marked as sent by the owner", async () => {
  const followUp = { ...baseItem, kind: "follow_up", key: "f", follow_up_id: 3, job_id: null, blocks: [{ label: "Email", text: "Hello" }] };
  const calls = mockApi({ "GET /action-center": [followUp], "POST /follow-ups/3/sent": null });
  renderAt(<ActionCenterPage />);

  await userEvent.click(await screen.findByRole("button", { name: "I sent it" }));

  await waitFor(() => expect(calls.some((call) => call.path === "/follow-ups/3/sent")).toBe(true));
});

test("a ready card for a supported board links to the assisted form and an unsupported one does not", async () => {
  const assistUrl = "https://jobs.lever.co/example/abc/apply#huntover=1";
  mockApi({ "GET /action-center": [{ ...ready, assist_url: assistUrl }] });

  renderAt(<ActionCenterPage />);

  expect(await screen.findByRole("link", { name: "Apply with assist" })).toHaveAttribute("href", assistUrl);
});

test("no assist link appears when the board is not supported", async () => {
  mockApi({ "GET /action-center": [ready] });

  renderAt(<ActionCenterPage />);

  await screen.findByText("Dear team");
  expect(screen.queryByRole("link", { name: "Apply with assist" })).toBeNull();
});

test("marking a card applied offers an undo that takes it back", async () => {
  const calls = mockApi({
    "GET /action-center": [ready],
    "POST /action-center/jobs/1/applied": { id: 5 },
    "DELETE /action-center/jobs/1/applied": null,
  });
  renderAt(<ActionCenterPage />);

  await userEvent.click(await screen.findByRole("button", { name: "Mark as applied" }));
  await userEvent.click(await screen.findByRole("button", { name: "Undo" }));

  await waitFor(() => expect(calls.some((call) => call.method === "DELETE" && call.path === "/action-center/jobs/1/applied")).toBe(true));
  await waitFor(() => expect(screen.queryByRole("button", { name: "Undo" })).toBeNull());
});
