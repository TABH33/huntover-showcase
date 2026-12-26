// Decides what goes into each control, in phases so the quick fields never wait on slow ones.
// The owner reviews everything and submits the form.
import { ROLES } from "./matching.js";

const FIELD_ROLES = ["first_name", "last_name", "full_name", "email", "phone", "location", "linkedin", "github", "portfolio"];
const FILE_ROLES = ["resume_file", "cover_letter_file"];
export const QUESTION_TIMEOUT_MS = 20000;
export const FILE_TIMEOUT_MS = 20000;
export const DRAFT_TIMEOUT_MS = 90000;

const silent = { progress() {}, log() {} };

export function withTimeout(promise, milliseconds, what) {
  let timer;
  const expired = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(`${what} took longer than ${milliseconds / 1000}s`)), milliseconds);
  });
  return Promise.race([promise, expired]).finally(() => clearTimeout(timer));
}

async function timed(step, notify, work) {
  const started = performance.now();
  try {
    const result = await work();
    notify.log(`${step} ok`, Math.round(performance.now() - started));
    return result;
  } catch (error) {
    notify.log(`${step} failed: ${error.message}`, Math.round(performance.now() - started));
    throw error;
  }
}

function summary(report, phase) {
  const parts = [`Filled ${report.filled.length}`, phase];
  if (report.review.length) parts.push(`${report.review.length} question(s) to review`);
  if (report.errors.length) parts.push(`${report.errors.length} problem(s)`);
  return parts.join(" · ");
}

export async function fillForm({ pack, controls, api, page, notify = silent, limits = {} }) {
  const report = { filled: [], review: [], left: [], errors: [] };
  const todo = controls.filter((control) => page.isEmpty(control));
  const timeouts = { question: QUESTION_TIMEOUT_MS, file: FILE_TIMEOUT_MS, ...limits };

  notify.progress(summary(report, "filling your details"));
  fillFields({ todo, pack, page, report, notify });
  notify.progress(summary(report, "attaching files"));
  await attachFiles({ todo, pack, api, page, report, notify, timeout: timeouts.file });
  notify.progress(summary(report, "checking your saved answers"));
  await answerQuestions({ todo, api, page, report, notify, timeout: timeouts.question });
  notify.progress(summary(report, "done"));
  return report;
}

function fillFields({ todo, pack, page, report, notify }) {
  const started = performance.now();
  for (const control of todo) {
    try {
      fillQuick({ control, pack, page, report });
    } catch (error) {
      report.errors.push(`${control.label}: ${error.message}`);
    }
  }
  notify.log("profile fields", Math.round(performance.now() - started));
}

function fillQuick({ control, pack, page, report }) {
  const { role, label } = control;
  if (role === ROLES.SENSITIVE) return report.left.push(`${label} (personal, left for you)`);
  if (role === ROLES.LEAVE) return report.left.push(`${label} (left for you)`);
  if (FIELD_ROLES.includes(role)) return fillValue(control, pack.applicant[role], page, report);
  if (role === "cover_letter_text") return fillValue(control, pack.cover_letter, page, report);
  return undefined;
}

function fillValue(control, value, page, report) {
  if (!value) return report.left.push(`${control.label} (nothing saved in your profile)`);
  page.chooseFor(control, value);
  report.filled.push({ label: control.label, from: "profile" });
}

async function attachFiles({ todo, pack, api, page, report, notify, timeout }) {
  const files = todo.filter((control) => FILE_ROLES.includes(control.role));
  await Promise.all(
    files.map(async (control) => {
      const { path, name } = fileSource(control, pack);
      if (!path) return report.left.push(`${control.label} (no file available)`);
      try {
        const file = await timed(`file ${name}`, notify, () => withTimeout(api.file(path), timeout, `Fetching ${name}`));
        page.attachFile(control.element, { name, type: file.type, base64: file.base64 });
        report.filled.push({ label: control.label, from: "file" });
      } catch (error) {
        report.errors.push(`${control.label}: ${error.message}`);
      }
      return undefined;
    }),
  );
}

function fileSource(control, pack) {
  if (control.role === "resume_file") return { path: pack.cv_url, name: pack.cv_filename };
  const owner = pack.applicant.full_name.replace(/ /g, "_");
  return { path: pack.cover_letter_file_url, name: `${owner}_Cover_Letter.docx` };
}

async function answerQuestions({ todo, api, page, report, notify, timeout }) {
  const questions = todo.filter((control) => control.role === ROLES.QUESTION);
  await Promise.all(
    questions.map(async (control) => {
      try {
        const found = await timed(`match "${control.label}"`, notify, () =>
          withTimeout(api.match(control.label), timeout, "Looking up your saved answer"),
        );
        if (usable(found) && page.chooseFor(control, found.answer)) {
          report.filled.push({ label: control.label, from: found.source });
          return;
        }
        report.review.push(reviewItem(control, found.reason || "No saved answer yet."));
      } catch (error) {
        report.errors.push(`${control.label}: ${error.message}`);
        report.review.push(reviewItem(control, `Lookup failed: ${error.message}`));
      }
    }),
  );
}

function usable(found) {
  return (found.source === "profile" || found.source === "bank") && Boolean(found.answer);
}

function reviewItem(control, note) {
  return { control, question: control.label, draft: "", note };
}

// Runs only when the owner presses "Draft my answer": this is the slow, model-backed step.
export async function draftAnswer({ item, api, notify = silent }) {
  const suggestion = await timed(`draft "${item.question}"`, notify, () =>
    withTimeout(api.suggest(item.question), DRAFT_TIMEOUT_MS, "Drafting the answer"),
  );
  return suggestion;
}

export async function acceptAnswer({ item, text, api, page }) {
  page.chooseFor(item.control, text);
  if (text.trim()) await api.saveAnswer(item.question, text.trim());
}
