import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";

import { Layout } from "../src/components/Layout";
import { mockApi, renderAt } from "./helpers";

function renderLayout() {
  renderAt(
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<p>home</p>} />
      </Route>
    </Routes>,
  );
}

test("a running autopilot offers to pause and shows no banner", async () => {
  mockApi({ "GET /action-center": [], "GET /autopilot": { paused: false, paused_at: null } });

  renderLayout();

  expect(await screen.findByRole("button", { name: "Pause autopilot" })).toBeEnabled();
  expect(screen.queryByText("Paused")).toBeNull();
});

test("pausing calls the API and shows the Paused banner", async () => {
  const calls = mockApi({
    "GET /action-center": [],
    "GET /autopilot": { paused: false, paused_at: null },
    "POST /autopilot/pause": { paused: true, paused_at: "2026-12-25T01:00:00Z" },
  });
  renderLayout();

  await userEvent.click(await screen.findByRole("button", { name: "Pause autopilot" }));

  expect(await screen.findByText("Paused")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Resume autopilot" })).toBeInTheDocument();
  expect(calls.some((call) => call.method === "POST" && call.path === "/autopilot/pause")).toBe(true);
});

test("a paused autopilot shows the banner on load and resumes on request", async () => {
  mockApi({
    "GET /action-center": [],
    "GET /autopilot": { paused: true, paused_at: "2026-12-25T01:00:00Z" },
    "POST /autopilot/resume": { paused: false, paused_at: null },
  });
  renderLayout();

  await userEvent.click(await screen.findByRole("button", { name: "Resume autopilot" }));

  await waitFor(() => expect(screen.queryByText("Paused")).toBeNull());
  expect(screen.getByRole("button", { name: "Pause autopilot" })).toBeInTheDocument();
});
