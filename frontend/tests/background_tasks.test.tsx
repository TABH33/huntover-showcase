import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ReplaceCvCard } from "../src/components/ReplaceCvCard";
import { TaskProgress } from "../src/components/TaskProgress";
import { mockApi, renderAt } from "./helpers";

const task = {
  id: "t1",
  kind: "cv",
  label: "Replacing your CV",
  state: "running",
  step: "Extracting skills with the local model",
  error: "",
  started_at: "2026-12-25T10:00:00Z",
  finished_at: null,
};

test("a running task shows its label and current step", async () => {
  mockApi({ "GET /tasks": [task] });
  renderAt(<TaskProgress />);

  expect(await screen.findByText("Replacing your CV")).toBeInTheDocument();
  expect(screen.getByText("Extracting skills with the local model")).toBeInTheDocument();
});

test("a failed task shows the reason", async () => {
  const failed = { ...task, state: "failed", step: "", error: "No text was found", finished_at: new Date().toISOString() };
  mockApi({ "GET /tasks": [failed] });
  renderAt(<TaskProgress />);

  expect(await screen.findByText("Failed: No text was found")).toBeInTheDocument();
});

test("a task that finished long ago is no longer shown", async () => {
  const old = { ...task, state: "done", step: "", finished_at: "2026-12-25T10:05:00Z" };
  mockApi({ "GET /tasks": [old] });
  renderAt(<TaskProgress />);

  await waitFor(() => expect(screen.queryByText("Replacing your CV")).not.toBeInTheDocument());
});

test("choosing a file uploads it to the replace endpoint without waiting for the parse", async () => {
  const sent: { path: string; file: FormDataEntryValue | null }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      sent.push({ path, file: (init?.body as FormData).get("file") });
      return new Response(JSON.stringify(task), { status: 202 });
    }),
  );
  renderAt(<ReplaceCvCard />);

  await userEvent.upload(
    screen.getByLabelText("New CV file"),
    new File(["cv"], "new_cv.pdf", { type: "application/pdf" }),
  );

  await waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0].path).toBe("/api/profile/cv");
  expect((sent[0].file as File).name).toBe("new_cv.pdf");
});
