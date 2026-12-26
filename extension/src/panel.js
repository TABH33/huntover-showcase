// The small panel on the application page: fill, review unknown questions, then you submit.
import { api } from "./api.js";
import { acceptAnswer, draftAnswer, fillForm } from "./filler.js";
import { isSubmitControl, looksSubmitted, readJobMarker } from "./matching.js";
import * as page from "./page.js";

const STORAGE_JOB = "huntover_job";
const STORAGE_ARMED = "huntover_armed";
const WATCH_MINUTES = 15;
const FILL_LIMIT_MS = 90000;
const MILLISECONDS_PER_MINUTE = 60000;
const NAVY = "#14213D";
const CREAM = "#F4EDE0";
const CORAL = "#F25C54";

const STYLE = `
  :host { all: initial; }
  .panel { position: fixed; right: 16px; bottom: 16px; width: 340px; max-height: 80vh; overflow: auto;
    background: ${NAVY}; color: ${CREAM}; font: 14px/1.4 system-ui, sans-serif; border-radius: 10px;
    padding: 12px; box-shadow: 0 6px 24px rgba(0,0,0,.35); z-index: 2147483647; }
  h2 { margin: 0 0 6px; font-size: 15px; }
  p { margin: 4px 0; }
  button { font: inherit; border: 0; border-radius: 6px; padding: 6px 10px; cursor: pointer;
    background: ${CREAM}; color: ${NAVY}; margin: 4px 4px 0 0; }
  button.primary { background: ${CORAL}; color: white; }
  textarea { width: 100%; box-sizing: border-box; min-height: 70px; margin-top: 4px; }
  .muted { opacity: .75; font-size: 12px; }
  .item { border-top: 1px solid rgba(244,237,224,.25); margin-top: 8px; padding-top: 8px; }
  ul { margin: 4px 0; padding-left: 18px; }
`;

const LOGGER = { progress() {}, log: (step, milliseconds) => console.info(`[HuntØver] ${step} (${milliseconds} ms)`) };

export function start() {
  const jobId = readJobMarker(location.hash, sessionStorage.getItem(STORAGE_JOB));
  if (!jobId) return;
  sessionStorage.setItem(STORAGE_JOB, String(jobId));
  const panel = new Panel(jobId);
  panel.mount();
}

function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

class Panel {
  constructor(jobId) {
    this.jobId = jobId;
    this.body = element("div", "", "panel");
    this.title = element("h2", "HuntØver assisted apply");
    this.status = element("p", "Loading your application pack…");
    this.results = element("div");
    this.pack = null;
  }

  mount() {
    const host = document.createElement("div");
    const shadow = host.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = STYLE;
    this.body.append(this.title, this.status, this.results);
    shadow.append(style, this.body);
    document.documentElement.append(host);
    this.load();
    this.watchSubmission();
  }

  async load() {
    try {
      this.pack = await api.pack(this.jobId);
    } catch (error) {
      this.status.textContent = `Could not reach HuntØver on localhost:8000 (${error.message}).`;
      return;
    }
    this.title.textContent = `${this.pack.title} at ${this.pack.company}`;
    this.status.textContent = "Review the form, then fill it. You press Submit yourself.";
    this.results.replaceChildren(this.button("Fill form", () => this.fill(), "primary"), this.appliedButton());
  }

  button(label, onClick, className = "") {
    const control = element("button", label, className);
    control.addEventListener("click", onClick);
    return control;
  }

  appliedButton() {
    return this.button("Mark as applied", () => this.markApplied());
  }

  async fill() {
    const notify = {
      progress: (text) => {
        this.status.textContent = text;
      },
      log: (step, milliseconds) => console.info(`[HuntØver] ${step} (${milliseconds} ms)`),
    };
    notify.progress("Filling…");
    const controls = page.scanControls();
    console.info(`[HuntØver] found ${controls.length} fillable control(s)`);
    try {
      const work = fillForm({ pack: this.pack, controls, api, page, notify });
      const report = await Promise.race([work, this.deadline()]);
      this.showReport(report);
    } catch (error) {
      console.error("[HuntØver] fill stopped", error);
      this.status.textContent = `Stopped: ${error.message}. Whatever was filled stays on the form.`;
      this.results.replaceChildren(this.button("Fill again", () => this.fill()), this.appliedButton());
    }
  }

  deadline() {
    return new Promise((_, reject) => {
      setTimeout(() => reject(new Error(`filling took longer than ${FILL_LIMIT_MS / 1000}s`)), FILL_LIMIT_MS);
    });
  }

  showReport(report) {
    this.status.textContent = `Filled ${report.filled.length} · ${report.review.length} question(s) to review · ${report.errors.length} problem(s). Check everything on the form.`;
    const nodes = [this.button("Fill again", () => this.fill()), this.appliedButton()];
    if (report.errors.length) {
      const problems = element("ul");
      report.errors.forEach((text) => problems.append(element("li", text)));
      nodes.push(element("p", "Problems:", "muted"), problems);
    }
    if (report.left.length) {
      const list = element("ul");
      report.left.forEach((text) => list.append(element("li", text)));
      nodes.push(element("p", "Left for you:", "muted"), list);
    }
    report.review.forEach((item) => nodes.push(this.reviewCard(item)));
    this.results.replaceChildren(...nodes);
  }

  reviewCard(item) {
    const card = element("div", "", "item");
    const answer = element("textarea");
    answer.value = item.draft;
    answer.placeholder = "Write your answer, or press Draft my answer";
    const done = element("p", "", "muted");
    const note = element("p", item.note, "muted");
    const draft = this.button("Draft my answer", async () => {
      draft.disabled = true;
      draft.textContent = "Drafting…";
      try {
        const suggestion = await draftAnswer({ item, api, notify: LOGGER });
        answer.value = suggestion.answer;
        note.textContent = suggestion.answer ? "Drafted from your saved answers. Edit it, then accept." : suggestion.reason || "Nothing to draft from yet; write it yourself.";
      } catch (error) {
        note.textContent = `Could not draft: ${error.message}`;
      } finally {
        draft.disabled = false;
        draft.textContent = "Draft my answer";
      }
    });
    const accept = this.button("Accept and save", async () => {
      await acceptAnswer({ item, text: answer.value, api, page });
      done.textContent = "Filled and saved to your answer bank.";
    });
    card.append(element("p", item.question), note, answer, draft, accept, done);
    return card;
  }

  async markApplied() {
    if (this.marking) return;
    this.marking = true;
    sessionStorage.removeItem(STORAGE_ARMED);
    try {
      await api.markApplied(this.jobId);
      this.status.textContent = "Marked as applied in HuntØver.";
    } catch (error) {
      this.status.textContent = `Could not mark it applied: ${error.message}`;
    } finally {
      this.marking = false;
    }
  }

  // Only a click you make on Submit arms this; the confirmation text then triggers the mark.
  watchSubmission() {
    document.addEventListener(
      "click",
      (event) => {
        const control = event.target.closest?.("button, input[type=submit]");
        const text = control?.textContent || control?.value || "";
        if (control && isSubmitControl({ type: control.type, text })) {
          sessionStorage.setItem(STORAGE_ARMED, String(Date.now()));
        }
      },
      true,
    );
    const deadline = Date.now() + WATCH_MINUTES * MILLISECONDS_PER_MINUTE;
    const timer = setInterval(() => {
      if (Date.now() > deadline) return clearInterval(timer);
      if (sessionStorage.getItem(STORAGE_ARMED) && looksSubmitted(document.body.innerText)) {
        clearInterval(timer);
        this.markApplied();
      }
    }, 1500);
  }
}
