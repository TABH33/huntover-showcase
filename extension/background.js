// The only network access of the extension: the local HuntOver API. Content scripts ask this
// worker to call it, so application pages never see the API and no other host is contacted.
const API_BASE = "http://localhost:8000";
const ALLOWED = [
  /^\/assist\/jobs\/\d+$/,
  /^\/assist\/cv$/,
  /^\/jobs\/\d+\/cover-letter\/file$/,
  /^\/answers\/suggest$/,
  /^\/answers\/match$/,
  /^\/answers$/,
  /^\/action-center\/jobs\/\d+\/applied$/,
  /^\/action-center$/,
];
const CHUNK = 0x8000;

function isAllowed(path) {
  return ALLOWED.some((pattern) => pattern.test(path));
}

function toBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let start = 0; start < bytes.length; start += CHUNK) {
    binary += String.fromCharCode(...bytes.subarray(start, start + CHUNK));
  }
  return btoa(binary);
}

async function callApi({ method = "GET", path, body }) {
  if (!isAllowed(path)) throw new Error(`Path not allowed: ${path}`);
  const response = await fetch(API_BASE + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw new Error(`HuntOver answered ${response.status}`);
  return response.status === 204 ? null : response.json();
}

async function fetchFile({ path }) {
  if (!isAllowed(path)) throw new Error(`Path not allowed: ${path}`);
  const response = await fetch(API_BASE + path);
  if (!response.ok) throw new Error(`HuntOver answered ${response.status}`);
  return { type: response.headers.get("content-type"), base64: toBase64(await response.arrayBuffer()) };
}

chrome.runtime.onMessage.addListener((message, _sender, reply) => {
  const work = message.kind === "file" ? fetchFile(message) : callApi(message);
  work.then((data) => reply({ ok: true, data }), (error) => reply({ ok: false, error: error.message }));
  return true;
});
