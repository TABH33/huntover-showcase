import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";

import { Layout } from "../src/components/Layout";
import { Wordmark } from "../src/components/Wordmark";
import { baseItem, mockApi, renderAt } from "./helpers";

test("the wordmark draws the slashed O in coral", () => {
  renderAt(<Wordmark />);

  const mark = screen.getByLabelText("HuntOver");

  expect(mark.textContent).toBe("HUNTØVER");
  expect(mark.querySelector(".slash")?.textContent).toBe("Ø");
});

test("the Action Center link shows how many items are waiting", async () => {
  mockApi({ "GET /action-center": [baseItem, { ...baseItem, key: "j" }] });

  renderAt(
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<p>home</p>} />
      </Route>
    </Routes>,
  );

  expect(await screen.findByLabelText("2 waiting")).toHaveClass("count");
});

test("no count badge shows when nothing is waiting", async () => {
  mockApi({ "GET /action-center": [] });

  renderAt(
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<p>home</p>} />
      </Route>
    </Routes>,
  );

  await screen.findByText("home");
  expect(screen.queryByLabelText(/waiting/)).toBeNull();
});
