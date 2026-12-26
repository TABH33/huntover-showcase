import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { FollowUpAction } from "../src/components/actions/FollowUpAction";
import { ReviewAction } from "../src/components/actions/ReviewAction";
import { useBusy } from "../src/hooks/useBusy";
import { baseItem, mockApi, NO_CONTENT, renderAt } from "./helpers";

const followUp = { ...baseItem, kind: "follow_up", follow_up_id: 4, blocks: [] };
const review = { ...baseItem, kind: "review", review_id: 9, blocks: [] };

test.each([
  ["I sent it", "/follow-ups/4/sent"],
  ["Dismiss", "/follow-ups/4/dismiss"],
])("%s on a follow-up refreshes the card even though the API replies 204", async (label, path) => {
  const onChanged = vi.fn();
  mockApi({ [`POST ${path}`]: NO_CONTENT });
  renderAt(<FollowUpAction item={followUp as never} onChanged={onChanged} />);

  await userEvent.click(screen.getByRole("button", { name: label }));

  await waitFor(() => expect(onChanged).toHaveBeenCalledOnce());
});

test("dismissing a review item refreshes the card on a 204", async () => {
  const onChanged = vi.fn();
  mockApi({ "POST /action-center/review/9/dismiss": NO_CONTENT });
  renderAt(<ReviewAction item={review as never} onChanged={onChanged} />);

  await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));

  await waitFor(() => expect(onChanged).toHaveBeenCalledOnce());
});

test("a failed call does not refresh the card and shows the error", async () => {
  const onChanged = vi.fn();
  mockApi({});
  renderAt(<FollowUpAction item={followUp as never} onChanged={onChanged} />);

  await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));

  expect(await screen.findByText(/no route/)).toBeInTheDocument();
  expect(onChanged).not.toHaveBeenCalled();
});

function Probe({ task }: { task: () => Promise<unknown> }) {
  const { run, error } = useBusy();
  return (
    <button onClick={async () => document.body.setAttribute("data-ok", String(await run(task)))}>
      go {error}
    </button>
  );
}

test("run() resolves true for a task that returns nothing and false for one that throws", async () => {
  renderAt(<Probe task={async () => undefined} />);
  await userEvent.click(screen.getByRole("button"));
  await waitFor(() => expect(document.body.getAttribute("data-ok")).toBe("true"));

  renderAt(<Probe task={async () => { throw new Error("boom"); }} />);
  await userEvent.click(screen.getAllByRole("button")[1]);
  await waitFor(() => expect(document.body.getAttribute("data-ok")).toBe("false"));
});
