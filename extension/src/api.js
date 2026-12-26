// All calls go through the extension's background worker, which only talks to localhost:8000.
function ask(message) {
  return new Promise((resolve, reject) => {
    chrome.runtime.sendMessage(message, (reply) => {
      if (chrome.runtime.lastError) return reject(new Error(chrome.runtime.lastError.message));
      return reply?.ok ? resolve(reply.data) : reject(new Error(reply?.error ?? "No answer"));
    });
  });
}

export const api = {
  pack: (jobId) => ask({ method: "GET", path: `/assist/jobs/${jobId}` }),
  match: (question) => ask({ method: "POST", path: "/answers/match", body: { question } }),
  suggest: (question) => ask({ method: "POST", path: "/answers/suggest", body: { question } }),
  saveAnswer: (question, answer) => ask({ method: "POST", path: "/answers", body: { question, answer } }),
  markApplied: (jobId) => ask({ method: "POST", path: `/action-center/jobs/${jobId}/applied` }),
  file: (path) => ask({ kind: "file", path }),
};
