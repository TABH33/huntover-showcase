import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";

import { AutopilotProvider } from "../src/components/Autopilot";
import { ActionCountProvider } from "../src/components/ActionCount";

type Reply = unknown | ((init?: RequestInit) => unknown);

// A reply with no body, as the API sends for dismiss, pin and undo.
export const NO_CONTENT = Symbol("no content");

export function mockApi(routes: Record<string, Reply>) {
  const calls: { method: string; path: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const path = input.replace(/^\/api/, "");
      calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      const reply = routes[`${method} ${path}`];
      if (reply === undefined) return new Response(JSON.stringify({ detail: `no route ${method} ${path}` }), { status: 404 });
      const value = typeof reply === "function" ? reply(init) : reply;
      if (value === NO_CONTENT) return new Response(null, { status: 204 });
      return new Response(JSON.stringify(value), { status: 200 });
    }),
  );
  return calls;
}

export function renderAt(element: ReactElement, path = "/") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ActionCountProvider>
        <AutopilotProvider>{element}</AutopilotProvider>
      </ActionCountProvider>
    </MemoryRouter>,
  );
}

export const baseItem = {
  key: "k",
  kind: "quick_apply",
  title: "Junior Developer",
  company: "Example Studio",
  reason: "Quick apply on SEEK. The letter is title-based.",
  url: "https://example.com/job/1",
  job_id: 1,
  application_id: null,
  follow_up_id: null,
  review_id: null,
  score: 70,
  letter_ready: false,
  pinned: false,
  assist_url: "",
  blocks: [],
  downloads: [],
};
