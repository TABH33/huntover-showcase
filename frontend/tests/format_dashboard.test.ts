import { fitTone, greeting, percentLabel, sourceName } from "../src/components/format";

test("a response rate shows as a percentage and a missing one as a dash", () => {
  expect(percentLabel(14.6)).toBe("14.6%");
  expect(percentLabel(30)).toBe("30%");
  expect(percentLabel(null)).toBe("–");
});

test("the greeting follows the hour", () => {
  expect(greeting(new Date("2026-12-25T08:00:00"))).toBe("Good morning");
  expect(greeting(new Date("2026-12-25T14:00:00"))).toBe("Good afternoon");
  expect(greeting(new Date("2026-12-25T20:00:00"))).toBe("Good evening");
});

test("job sources map to a readable name", () => {
  expect(sourceName("seek_alert", "")).toBe("SEEK");
  expect(sourceName("indeed_alert", "")).toBe("Indeed");
  expect(sourceName("greenhouse", "greenhouse")).toBe("Greenhouse");
  expect(sourceName("manual", "")).toBe("Company site");
});

test("fit scores map to badge tones", () => {
  expect([fitTone(85), fitTone(65), fitTone(40), fitTone(null)]).toEqual(["high", "good", "fair", "fair"]);
});
