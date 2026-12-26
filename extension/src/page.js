// Reads and fills the form controls of an application page. Nothing here submits a form.
import { classifyField, pickOption, ROLES } from "./matching.js";

const NOISE = /[*✱]|\(optional\)|\(required\)|\brequired\b/gi;
const MAX_QUESTION_LENGTH = 300;

export function cleanLabel(text) {
  return text.replace(NOISE, " ").replace(/\s+/g, " ").trim();
}

function textOf(node) {
  return node ? cleanLabel(node.textContent ?? "") : "";
}

function labelOf(element) {
  const direct = [...(element.labels ?? [])].map(textOf).find(Boolean);
  if (direct) return direct;
  const aria = element.getAttribute("aria-label");
  if (aria) return cleanLabel(aria);
  const labelledBy = element.getAttribute("aria-labelledby");
  if (labelledBy) {
    const joined = labelledBy.split(/\s+/).map((id) => textOf(document.getElementById(id))).join(" ");
    if (joined.trim()) return cleanLabel(joined);
  }
  return containerLabel(element) || cleanLabel(element.getAttribute("placeholder") ?? "");
}

// Some boards (Lever's custom questions) put the question in a div beside the input, not a <label>.
const LABEL_BLOCK = "legend, [class*=label], [class*=question-text], h3, h4";
const MAX_LEVELS_UP = 5;

function containerLabel(element) {
  let container = element.parentElement;
  for (let level = 0; container && level < MAX_LEVELS_UP; level += 1) {
    const block = [...container.querySelectorAll(LABEL_BLOCK)].find(
      (candidate) => !candidate.contains(element) && textOf(candidate),
    );
    if (block) return textOf(block).slice(0, MAX_QUESTION_LENGTH);
    container = container.parentElement;
  }
  return "";
}

function groupQuestion(radios) {
  const container = radios[0].closest("fieldset, [role=radiogroup], [role=group]");
  const legend = container?.querySelector("legend");
  if (legend) return textOf(legend).slice(0, MAX_QUESTION_LENGTH);
  return containerLabel(radios[0]);
}

function optionLabel(radio) {
  return [...(radio.labels ?? [])].map(textOf).find(Boolean) ?? cleanLabel(radio.value);
}

const defaultVisible = (element) => element.type === "file" || element.getClientRects().length > 0;

export function scanControls(root = document, isVisible = defaultVisible) {
  const controls = [];
  const radiosByName = new Map();
  for (const element of root.querySelectorAll("input, textarea, select")) {
    if (element.disabled || !isVisible(element)) continue;
    if (element.type === "radio") {
      radiosByName.set(element.name, [...(radiosByName.get(element.name) ?? []), element]);
      continue;
    }
    const label = labelOf(element);
    const text = `${label} ${element.name} ${element.id}`;
    const type = element.tagName === "SELECT" ? "select" : element.type;
    const role = classifyField({ type, text, autocomplete: element.autocomplete ?? "" });
    if (role !== ROLES.SKIP) controls.push({ element, role, label, type });
  }
  for (const radios of radiosByName.values()) {
    const label = groupQuestion(radios);
    const role = classifyField({ type: "radio", text: label });
    if (role !== ROLES.SKIP) controls.push({ element: radios[0], radios, role, label, type: "radio" });
  }
  return controls;
}

export function isEmpty(control) {
  if (control.type === "radio") return !control.radios.some((radio) => radio.checked);
  if (control.type === "file") return control.element.files.length === 0;
  if (control.type === "select") return control.element.selectedIndex <= 0;
  return control.element.value.trim() === "";
}

function announce(element) {
  element.dispatchEvent(new Event("input", { bubbles: true }));
  element.dispatchEvent(new Event("change", { bubbles: true }));
  element.dispatchEvent(new Event("blur", { bubbles: true }));
}

export function setText(element, value) {
  const prototype = element.tagName === "TEXTAREA" ? HTMLTextAreaElement : HTMLInputElement;
  Object.getOwnPropertyDescriptor(prototype.prototype, "value").set.call(element, value);
  announce(element);
}

export function chooseFor(control, answer) {
  if (control.type === "radio") {
    const index = pickOption(control.radios.map(optionLabel), answer);
    if (index < 0) return false;
    control.radios[index].click();
    return true;
  }
  if (control.type === "select") {
    const options = [...control.element.options];
    const index = pickOption(options.map((option) => option.text), answer);
    if (index < 0) return false;
    control.element.value = options[index].value;
    announce(control.element);
    return true;
  }
  setText(control.element, answer);
  return true;
}

export function attachFile(input, { name, type, base64 }) {
  const bytes = Uint8Array.from(atob(base64), (character) => character.charCodeAt(0));
  const transfer = new DataTransfer();
  transfer.items.add(new File([bytes], name, { type }));
  input.files = transfer.files;
  announce(input);
}
