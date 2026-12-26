// Pure rules for deciding what a form control is asking for. No DOM access, so they are testable.
export const ROLES = {
  SKIP: "skip",
  LEAVE: "leave",
  SENSITIVE: "sensitive",
  QUESTION: "question",
};

const NEVER_FILL = /captcha|password|g-recaptcha|h-captcha|honeypot|consent|agree|terms|privacy|gdpr/;
const SENSITIVE =
  /gender|pronoun|race|ethnic|disabilit|veteran|sexual|religio|indigenous|aboriginal|\bage\b|date of birth|birth|marital|criminal/;
const TEXT_RULES = [
  ["email", /e-?mail/],
  ["phone", /phone|mobile|\btel\b/],
  ["linkedin", /linkedin/],
  ["github", /github/],
  ["portfolio", /portfolio|personal (web)?site|website|your url|^url\b/],
  ["first_name", /first.?name|given.?name|fname/],
  ["last_name", /last.?name|family.?name|surname|lname/],
  ["full_name", /^(your |full |legal |preferred )?(full )?name\b|full.?name|your name|legal name/],
  ["location", /current location|\blocation\b|\bcity\b|suburb|where (are you|do you) (based|live)/],
];
const COMPANY_FIELD = /current (company|employer)|company website|employer/;
const MIN_QUESTION_LENGTH = 8;

export function classifyField({ type, text, autocomplete = "" }) {
  const haystack = `${text} ${autocomplete}`.toLowerCase().trim();
  if (["hidden", "submit", "button", "password", "image", "reset", "checkbox"].includes(type)) {
    return ROLES.SKIP;
  }
  if (NEVER_FILL.test(haystack)) return ROLES.SKIP;
  if (SENSITIVE.test(haystack)) return ROLES.SENSITIVE;
  if (type === "file") return classifyFile(haystack);
  if (type === "email") return "email";
  if (type === "tel") return "phone";
  if (/cover.?letter/.test(haystack)) return "cover_letter_text";
  if (COMPANY_FIELD.test(haystack)) return ROLES.LEAVE;
  for (const [role, pattern] of TEXT_RULES) {
    if (pattern.test(haystack)) return role;
  }
  return haystack.length >= MIN_QUESTION_LENGTH ? ROLES.QUESTION : ROLES.SKIP;
}

function classifyFile(haystack) {
  if (/cover.?letter/.test(haystack)) return "cover_letter_file";
  if (/resume|cv|curriculum/.test(haystack)) return "resume_file";
  return ROLES.SKIP;
}

// Picks the option that matches an answer such as "Yes" or "Australian citizen"; -1 when unsure.
export function pickOption(options, answer) {
  const wanted = answer.trim().toLowerCase();
  if (!wanted) return -1;
  const cleaned = options.map((option) => option.trim().toLowerCase());
  const exact = cleaned.indexOf(wanted);
  if (exact >= 0) return exact;
  const yesNo = wanted.match(/^(yes|no)\b/);
  if (yesNo) {
    const starts = cleaned.findIndex((option) => option.startsWith(yesNo[1]));
    if (starts >= 0) return starts;
  }
  return cleaned.findIndex((option) => option.length > 2 && (wanted.includes(option) || option.includes(wanted)));
}

export function looksSubmitted(text) {
  return /thank you for (applying|your application)|application (has been |was )?(submitted|received|sent)|we('ve| have) received your application|successfully submitted/i.test(
    text,
  );
}

export function isSubmitControl({ type, text }) {
  return type === "submit" || /^(submit|apply|send application|submit application)\b/i.test(text.trim());
}

export function readJobMarker(hash, remembered) {
  const found = /huntover=(\d+)/.exec(hash);
  return found ? Number(found[1]) : remembered ? Number(remembered) : null;
}
