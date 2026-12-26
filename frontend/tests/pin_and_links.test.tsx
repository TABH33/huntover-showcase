import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { PinButton } from "../src/components/PinButton";
import { ProfileLinksCard } from "../src/components/ProfileLinksCard";
import { mockApi, renderAt } from "./helpers";

test("an unpinned job can be pinned and the list is refreshed", async () => {
  const onChanged = vi.fn();
  const calls = mockApi({ "PUT /jobs/3/pin": null });
  renderAt(<PinButton jobId={3} pinned={false} onChanged={onChanged} />);

  await userEvent.click(screen.getByRole("button", { name: "Pin to top" }));

  await waitFor(() => expect(onChanged).toHaveBeenCalled());
  expect(calls.some((call) => call.method === "PUT" && call.path === "/jobs/3/pin")).toBe(true);
});

test("a pinned job offers Unpin", async () => {
  const calls = mockApi({ "DELETE /jobs/3/pin": null });
  renderAt(<PinButton jobId={3} pinned onChanged={() => undefined} />);

  await userEvent.click(screen.getByRole("button", { name: "Unpin" }));

  await waitFor(() => expect(calls.some((call) => call.method === "DELETE")).toBe(true));
});

test("GitHub and portfolio links are edited and saved with the rest of the profile", async () => {
  const profile = { full_name: "Ada Example", email: "ada@example.com", linkedin: "", github: "", portfolio: "" };
  const calls = mockApi({ "GET /profile": profile, "PUT /profile": profile });
  renderAt(<ProfileLinksCard />);

  await userEvent.type(await screen.findByLabelText("GitHub"), "https://github.example/ada");
  await userEvent.type(screen.getByLabelText("Portfolio"), "https://ada.example");
  await userEvent.click(screen.getByRole("button", { name: "Save links" }));

  await waitFor(() => expect(calls.some((call) => call.method === "PUT")).toBe(true));
  const saved = calls.find((call) => call.method === "PUT")?.body as Record<string, string>;
  expect(saved).toMatchObject({ full_name: "Ada Example", github: "https://github.example/ada", portfolio: "https://ada.example" });
});
