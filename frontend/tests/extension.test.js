import { readFileSync } from "node:fs";

import { describe, expect, it, vi } from "vitest";

import { acceptAnswer, fillForm } from "../../extension/src/filler.js";
import {
  classifyField,
  isSubmitControl,
  looksSubmitted,
  pickOption,
  readJobMarker,
} from "../../extension/src/matching.js";
import * as realPage from "../../extension/src/page.js";

const FORM = `
<form>
  <label>Full name * <input name="name"></label>
  <label>Email <input type="email" name="email"></label>
  <label>Phone <input name="phone"></label>
  <label>LinkedIn URL <input name="urls[LinkedIn]"></label>
  <label>GitHub <input name="urls[GitHub]"></label>
  <label>Resume/CV <input type="file" name="resume"></label>
  <label>Why AI? <textarea name="q1"></textarea></label>
  <label>Tell us about a project you are proud of <textarea name="q2"></textarea></label>
  <fieldset>
    <legend>Are you legally authorised to work in Australia?</legend>
    <label><input type="radio" name="rights" value="y"> Yes</label>
    <label><input type="radio" name="rights" value="n"> No</label>
  </fieldset>
  <label>Gender <select name="gender"><option>Select</option><option>Female</option></select></label>
  <label><input type="checkbox" name="consent"> I agree to the privacy policy</label>
</form>`;

const PACK = {
  title: "Backend Engineer",
  company: "Example",
  applicant: {
    first_name: "Ada",
    last_name: "Example",
    full_name: "Ada Example",
    email: "ada@example.com",
    phone: "0400 000 000",
    location: "Sydney",
    linkedin: "https://linkedin.example/in/ada",
    github: "",
    portfolio: "",
  },
  cover_letter: "Dear team",
  cover_letter_file_url: "/jobs/1/cover-letter/file",
  cv_url: "/assist/cv",
  cv_filename: "Ada_Example_CV.pdf",
};

function fakeApi() {
  const answers = {
    "Why AI?": { source: "bank", answer: "Because it compounds.", reason: "" },
    "Are you legally authorised to work in Australia?": { source: "profile", answer: "Yes", reason: "" },
  };
  return {
    match: vi.fn(async (question) => answers[question] ?? { source: "none", answer: "", reason: "" }),
    suggest: vi.fn(async () => ({ source: "adapted", answer: "A drafted answer.", reason: "" })),
    saveAnswer: vi.fn(async () => ({})),
    file: vi.fn(async () => ({ type: "application/pdf", base64: "AA==" })),
  };
}

function pageWithStubbedFile() {
  return { ...realPage, attachFile: vi.fn() };
}

describe("classifyField", () => {
  it.each([
    [{ type: "text", text: "First name" }, "first_name"],
    [{ type: "text", text: "Surname" }, "last_name"],
    [{ type: "text", text: "Mobile number" }, "phone"],
    [{ type: "text", text: "LinkedIn profile" }, "linkedin"],
    [{ type: "file", text: "Upload your CV" }, "resume_file"],
    [{ type: "file", text: "Cover letter" }, "cover_letter_file"],
    [{ type: "textarea", text: "Cover letter" }, "cover_letter_text"],
    [{ type: "text", text: "Gender identity" }, "sensitive"],
    [{ type: "text", text: "g-recaptcha-response" }, "skip"],
    [{ type: "checkbox", text: "I agree" }, "skip"],
    [{ type: "text", text: "Why do you want to work here?" }, "question"],
  ])("%j is %s", (field, expected) => {
    expect(classifyField(field)).toBe(expected);
  });
});

describe("pickOption", () => {
  it("matches yes and no by their first word", () => {
    expect(pickOption(["Yes, I do", "No"], "Yes")).toBe(0);
    expect(pickOption(["Yes", "No"], "No")).toBe(1);
  });

  it("matches a longer saved answer to an option it contains", () => {
    expect(pickOption(["Citizen", "Visa holder"], "Australian citizen")).toBe(0);
  });

  it("returns -1 when unsure", () => {
    expect(pickOption(["A", "B"], "")).toBe(-1);
  });
});

describe("submission and markers", () => {
  it("recognises a confirmation page and a submit button", () => {
    expect(looksSubmitted("Thank you for applying to Example")).toBe(true);
    expect(looksSubmitted("Please complete the form")).toBe(false);
    expect(isSubmitControl({ type: "button", text: "Submit application" })).toBe(true);
    expect(isSubmitControl({ type: "button", text: "Add another" })).toBe(false);
  });

  it("reads the job from the link marker or the remembered value", () => {
    expect(readJobMarker("#huntover=42", null)).toBe(42);
    expect(readJobMarker("", "7")).toBe(7);
    expect(readJobMarker("", null)).toBeNull();
  });
});

describe("fillForm", () => {
  async function run() {
    document.body.innerHTML = FORM;
    const page = pageWithStubbedFile();
    const api = fakeApi();
    const controls = page.scanControls(document, () => true);
    const report = await fillForm({ pack: PACK, controls, api, page });
    return { report, page, api };
  }

  it("fills the applicant details, the CV, saved answers and the work-rights choice", async () => {
    const { report, page } = await run();

    expect(document.querySelector("[name=name]").value).toBe("Ada Example");
    expect(document.querySelector("[name=email]").value).toBe("ada@example.com");
    expect(document.querySelector("[name=q1]").value).toBe("Because it compounds.");
    expect(document.querySelector("[name=rights][value=y]").checked).toBe(true);
    expect(page.attachFile).toHaveBeenCalledOnce();
    expect(report.filled.length).toBeGreaterThanOrEqual(6);
  });

  it("leaves personal questions, consent boxes and unknown questions for the owner", async () => {
    const { report } = await run();

    expect(document.querySelector("[name=consent]").checked).toBe(false);
    expect(report.left.some((text) => text.startsWith("Gender"))).toBe(true);
    expect(report.left.some((text) => text.startsWith("GitHub"))).toBe(true);
    expect(report.review.map((item) => item.question)).toEqual([
      "Tell us about a project you are proud of",
    ]);
  });

  it("does not overwrite what is already typed", async () => {
    document.body.innerHTML = FORM;
    document.querySelector("[name=phone]").value = "0411 111 111";
    const page = pageWithStubbedFile();

    await fillForm({ pack: PACK, controls: page.scanControls(document, () => true), api: fakeApi(), page });

    expect(document.querySelector("[name=phone]").value).toBe("0411 111 111");
  });

  it("fills an accepted answer and saves it to the answer bank", async () => {
    const { report, page, api } = await run();
    const item = report.review[0];

    await acceptAnswer({ item, text: "A reliable data pipeline.", api, page });

    expect(document.querySelector("[name=q2]").value).toBe("A reliable data pipeline.");
    expect(api.saveAnswer).toHaveBeenCalledWith(item.question, "A reliable data pipeline.");
  });
});


const LEVER_FORM = readFileSync("tests/fixtures/acme_lever_form.html", "utf-8");
const LEVER_PACK = {
  ...PACK,
  applicant: { ...PACK.applicant, github: "https://github.example/ada" },
};
const LEVER_ANSWERS = {
  "Are you legally authorized to work in the country you are applying for?": { source: "profile", answer: "Yes" },
  "Will you now or in the future require sponsorship for employment visa status?": { source: "profile", answer: "No" },
  "What is your notice period?": { source: "bank", answer: "Two weeks" },
};

function leverApi(overrides = {}) {
  return {
    ...fakeApi(),
    match: vi.fn(async (question) => LEVER_ANSWERS[question] ?? { source: "none", answer: "", reason: "" }),
    ...overrides,
  };
}

async function fillLever(api, extra = {}) {
  document.body.innerHTML = LEVER_FORM;
  const page = pageWithStubbedFile();
  const controls = page.scanControls(document, () => true);
  const progress = [];
  const notify = { progress: (text) => progress.push(text), log: vi.fn() };
  const report = await fillForm({ pack: LEVER_PACK, controls, api, page, notify, ...extra });
  return { report, page, progress, notify };
}

describe("a Lever application form", () => {
  it("fills the details, the CV, the links and the saved answers", async () => {
    const { report, page } = await fillLever(leverApi());

    expect(document.querySelector("[name=name]").value).toBe("Ada Example");
    expect(document.querySelector("[name=email]").value).toBe("ada@example.com");
    expect(document.querySelector("[name=phone]").value).toBe("0400 000 000");
    expect(document.querySelector("[name=location]").value).toBe("Sydney");
    expect(document.querySelector("[name='urls[LinkedIn]']").value).toBe("https://linkedin.example/in/ada");
    expect(page.attachFile).toHaveBeenCalledOnce();
    expect(document.querySelector("[name$='[field3]']").value).toBe("Two weeks");
    expect(document.querySelector("[name$='[field5]'][value=Yes]").checked).toBe(true);
    expect(document.querySelector("[name$='[field6]'][value=No]").checked).toBe(true);
    expect(report.errors).toEqual([]);
  });

  it("reads the question text from the label block beside each custom question", async () => {
    const api = leverApi();

    await fillLever(api);

    const asked = api.match.mock.calls.map(([question]) => question);
    expect(asked).toContain("Where are you currently based?");
    expect(asked).toContain("What are your salary expectations?");
    expect(asked).not.toContain("Type your response");
  });

  it("never calls the model while filling and offers unknown questions for drafting", async () => {
    const api = leverApi();

    const { report } = await fillLever(api);

    expect(api.suggest).not.toHaveBeenCalled();
    expect(report.review.map((item) => item.question)).toEqual(
      expect.arrayContaining(["Where are you currently based?", "What are your salary expectations?"]),
    );
  });

  it("leaves the current company, consent boxes and hidden fields alone", async () => {
    const { report } = await fillLever(leverApi());

    expect(document.querySelector("[name=org]").value).toBe("");
    expect(report.left.some((text) => text.startsWith("Current company"))).toBe(true);
    expect([...document.querySelectorAll("input[type=checkbox]")].some((box) => box.checked)).toBe(false);
    expect(document.querySelector("[name=h-captcha-response]").value).toBe("");
  });

  it("fills the quick fields before any slow lookup and reports progress", async () => {
    const api = leverApi({ match: vi.fn(() => new Promise(() => {})) });

    const { report, progress } = await fillLever(api, { limits: { question: 30 } });

    expect(document.querySelector("[name=name]").value).toBe("Ada Example");
    expect(report.errors.length).toBeGreaterThan(0);
    expect(report.errors[0]).toMatch(/took longer than/);
    expect(progress[0]).toMatch(/filling your details/);
    expect(progress.at(-1)).toMatch(/done/);
    expect(progress.some((text) => text.startsWith("Filled 6"))).toBe(true);
  });

  it("reports a failed file step without stopping the rest", async () => {
    const api = leverApi({ file: vi.fn(async () => { throw new Error("HuntOver answered 500"); }) });

    const { report } = await fillLever(api);

    expect(report.errors).toEqual([expect.stringContaining("HuntOver answered 500")]);
    expect(document.querySelector("[name=email]").value).toBe("ada@example.com");
    expect(document.querySelector("[name$='[field3]']").value).toBe("Two weeks");
  });

  it("logs every step with its timing", async () => {
    const { notify } = await fillLever(leverApi());

    const steps = notify.log.mock.calls.map(([step]) => step);
    expect(steps).toContain("profile fields");
    expect(steps.some((step) => step.startsWith("file Ada_Example_CV.pdf ok"))).toBe(true);
    expect(steps.some((step) => step.startsWith('match "What is your notice period?" ok'))).toBe(true);
  });
});
