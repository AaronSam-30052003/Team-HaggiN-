const TOKEN_KEY = "mavcode_jwt";

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json();
}

export const api = {
  health: () => request("/api/health"),
  register: (payload) => request("/api/auth/register", { method: "POST", body: JSON.stringify(payload) }),
  login: (payload) => request("/api/auth/login", { method: "POST", body: JSON.stringify(payload) }),
  me: () => request("/api/auth/me"),
  listChallenges: () => request("/api/challenges"),
  createChallenge: (payload) => request("/api/challenges", { method: "POST", body: JSON.stringify(payload) }),
  updateChallenge: (id, payload) => request(`/api/challenges/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  mySessions: () => request("/api/sessions/mine"),
  startSession: (payload) => request("/api/sessions", { method: "POST", body: JSON.stringify(payload) }),
  getSession: (sid) => request(`/api/sessions/${sid}`),
  switchLanguage: (sid, payload) => request(`/api/sessions/${sid}/language`, { method: "POST", body: JSON.stringify(payload) }),
  signoutLock: (sid) => request(`/api/sessions/${sid}/signout-lock`, { method: "POST" }),
  skipChallenge: (sid) => request(`/api/sessions/${sid}/skip`, { method: "POST" }),
  getDiff: (sid, revId) => request(`/api/sessions/${sid}/diff?rev_id=${revId}`),
  autosave: (sid, payload) => request(`/api/sessions/${sid}/autosave`, { method: "POST", body: JSON.stringify(payload) }),
  lintPrompt: (sid, prompt) => request(`/api/sessions/${sid}/lint`, { method: "POST", body: JSON.stringify({ prompt }) }),
  sendChat: (sid, payload) => request(`/api/sessions/${sid}/chat`, { method: "POST", body: JSON.stringify(payload) }),
  runTests: (sid, code, includeDebug = false, deltas = {}) =>
    request(`/api/sessions/${sid}/run-tests`, { method: "POST", body: JSON.stringify({ code, include_debug: includeDebug, ...deltas }) }),
  injectBug: (sid) => request(`/api/sessions/${sid}/inject-bug`, { method: "POST" }),
  recordIntegrity: (sid, event_type, details) =>
    request(`/api/sessions/${sid}/integrity`, { method: "POST", body: JSON.stringify({ event_type, details }) }),
  submitSession: (sid, code, autoTimeout = false, deltas = {}) =>
    request(`/api/sessions/${sid}/submit`, { method: "POST", body: JSON.stringify({ code, auto_timeout: autoTimeout, ...deltas }) }),
  getScorecards: () => request("/api/evaluator/scorecards"),
  askEvaluatorAssistant: (question) =>
    request("/api/evaluator/assistant", { method: "POST", body: JSON.stringify({ question }) }),
  getReplay: (sid) => request(`/api/evaluator/sessions/${sid}/replay`),
  excelExportUrl: () => `/api/evaluator/export/excel?token=${encodeURIComponent(getToken())}`,
};
