import { api, getToken, setToken } from "./api.js";
import {
  renderChallengeFunnelChart,
  renderQuadrantChart,
  renderQuestionTimeChart,
  renderRubricChart,
  renderTokenSparkline,
  renderViolationsChart,
  resizeEvaluatorCharts,
} from "./charts.js";
import { getEditorCode, initEditor, setEditorCode, setEditorTheme } from "./editor.js";
import { enterFocusFullscreen, startProctorMonitoring, stopProctorMonitoring } from "./proctor.js";
import { initSkyCanvas } from "./sky.js";

const state = {
  user: null,
  challenges: [],
  selectedLang: "python",
  progressData: null,
  session: null,
  timerInterval: null,
  autosaveInterval: null,
  remainingSec: 0,
  lastCompressedPrompt: "",
  candidatesCache: [],
  evaluatorData: null,
  evalFilter: "all",
  evalTab: "quick",
  pendingNextChallengeId: null,
  replayData: null,
  flightIndex: 0,
  flightTimer: null,
  ws: null,
  evalPollInterval: null,
  codeByLang: {},
  usagePopupShown: {},
  pendingCodingSec: 0,
  pendingPromptingSec: 0,
  activeActivityMode: "coding",
  lastPromptActivityAt: 0,
  aiBusy: false,
};

const esc = (s) =>
  String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");

async function boot() {
  initSkyCanvas();
  initTheme();
  bindButtonRipples();
  bindAuthEvents();
  bindNavigation();
  bindArenaEvents();
  bindAdminEvents();
  bindEvaluatorAssistant();
  checkBackendHealth();

  if (getToken()) {
    try {
      const user = await api.me();
      await enterAuthenticatedApp(user);
      return;
    } catch {
      setToken("");
    }
  }
  showAuthGate();
}

async function checkBackendHealth() {
  try {
    const h = await api.health();
    const banner = document.getElementById("db-health-banner");
    if (!banner) return;
    if (h.database_ok === false) {
      banner.textContent = `Database unavailable: ${h.database_error || "Check DATABASE_URL or POSTGRES_URL in environment settings."}`;
      banner.classList.remove("hidden");
    } else if (h.database_source === "vercel_tmp_ephemeral") {
      banner.textContent = "Vercel temporary storage active. Configure POSTGRES_URL or DATABASE_URL in Vercel Storage/Environment Variables for persistent data.";
      banner.classList.remove("hidden");
    } else {
      banner.classList.add("hidden");
    }
  } catch {
    // Ignore health probe network error
  }
}

function bindButtonRipples() {
  document.addEventListener("pointerdown", (ev) => {
    const target = ev.target.closest(".btn, .nav-tab, .lang-pill, .btn-auth-submit, .auth-corner-badge, .btn-link");
    if (!target || target.disabled) return;
    const rect = target.getBoundingClientRect();
    const size = Math.max(rect.width, rect.height);
    const wave = document.createElement("span");
    wave.className = "ripple-wave";
    wave.style.width = `${size}px`;
    wave.style.height = `${size}px`;
    wave.style.left = `${ev.clientX - rect.left - size / 2}px`;
    wave.style.top = `${ev.clientY - rect.top - size / 2}px`;
    target.appendChild(wave);
    setTimeout(() => wave.remove(), 550);
  });
}

function formatStructuredAiMessage(rawText) {
  const clean = String(rawText || "").replaceAll("**", "").replaceAll("__", "");
  const segments = clean.split(/(```[\s\S]*?```)/g);
  return segments
    .map((seg) => {
      if (seg.startsWith("```")) {
        const codeOnly = seg.replace(/^```[^\n]*\n?/, "").replace(/```$/, "").trim();
        return `<pre class="ai-code-block">${esc(codeOnly)}</pre>`;
      }
      return seg
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean)
        .map((line) => {
          const match = line.match(/^([A-Za-z ]{2,20}):\s*(.+)$/);
          if (match) {
            return `<div class="ai-struct-line"><span class="ai-struct-key">${esc(match[1])}:</span> ${esc(match[2])}</div>`;
          }
          return `<div class="ai-struct-line">${esc(line)}</div>`;
        })
        .join("");
    })
    .join("");
}

function initTheme() {
  const saved = localStorage.getItem("hex_theme") || "light";
  applyTheme(saved);
  document.getElementById("btn-theme-toggle").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "light";
    applyTheme(cur === "light" ? "dark" : "light");
  });
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("hex_theme", theme);
  document.getElementById("btn-theme-toggle").textContent = theme === "light" ? "Dark Mode" : "Light Mode";
  setEditorTheme(theme);
}

function clearAuthInputs() {
  ["login-email", "login-password", "reg-name", "reg-email", "reg-password"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) {
      el.value = "";
      el.setAttribute("readonly", "readonly");
    }
  });
  const lp = document.getElementById("login-password");
  const rp = document.getElementById("reg-password");
  if (lp) lp.type = "password";
  if (rp) rp.type = "password";
}

function showAuthGate() {
  state.user = null;
  document.body.classList.remove("studio-mode");
  clearInterval(state.timerInterval);
  clearInterval(state.autosaveInterval);
  clearInterval(state.flightTimer);
  clearInterval(state.evalPollInterval);
  state.evalPollInterval = null;
  stopProctorMonitoring();
  if (state.ws) state.ws.close();
  clearAuthInputs();
  document.getElementById("view-auth").classList.remove("hidden");
  document.getElementById("main-nav").classList.add("hidden");
  document.getElementById("user-chip").classList.add("hidden");
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
}

async function enterAuthenticatedApp(user) {
  state.user = user;
  clearAuthInputs();
  document.getElementById("view-auth").classList.add("hidden");
  document.getElementById("main-nav").classList.remove("hidden");
  document.getElementById("user-chip").classList.remove("hidden");
  document.getElementById("user-chip-name").textContent = user.full_name;
  document.getElementById("user-chip-role").textContent = user.role.toUpperCase();

  const isEval = user.role === "admin" || user.role === "evaluator";
  document.querySelectorAll(".eval-only").forEach((el) => el.classList.toggle("hidden", !isEval));
  document.querySelectorAll(".cand-only").forEach((el) => el.classList.toggle("hidden", isEval));

  await loadChallenges();
  if (isEval) {
    switchView("evaluator");
  } else {
    switchView("arena");
    await loadMyProgress();
  }
  connectLiveWebSocket();
}

function startEvaluatorPollingFallback() {
  if (state.evalPollInterval) return;
  const isEval = state.user?.role === "admin" || state.user?.role === "evaluator";
  if (!isEval) return;
  const ticker = document.getElementById("live-ticker-text");
  if (ticker) ticker.textContent = "Live Telemetry · Polling sync active (10s)";
  state.evalPollInterval = setInterval(async () => {
    if (!getToken()) return;
    if (state.user?.role === "admin" || state.user?.role === "evaluator") {
      await loadEvaluator();
    }
  }, 10000);
}

function connectLiveWebSocket() {
  if (state.ws) state.ws.close();
  clearInterval(state.evalPollInterval);
  state.evalPollInterval = null;
  try {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws/live?token=${encodeURIComponent(getToken())}`);
    state.ws = ws;

    ws.onmessage = async (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        const ticker = document.getElementById("live-ticker-text");
        if (ticker) {
          const d = msg.data || {};
          ticker.textContent = `[${new Date(msg.timestamp).toLocaleTimeString()}] ${msg.event} · ${d.candidate || ""} ${d.total_score != null ? `${d.total_score}/100` : d.flags != null ? `Flags: ${d.flags}` : ""}`;
        }
        if ((msg.event === "session_submitted" || msg.event === "session_terminated") && (state.user?.role === "admin" || state.user?.role === "evaluator")) {
          await loadEvaluator();
        }
      } catch {
        // ignore
      }
    };
    ws.onerror = () => startEvaluatorPollingFallback();
    ws.onclose = () => startEvaluatorPollingFallback();
  } catch {
    startEvaluatorPollingFallback();
  }
}

function setAuthMode(isLogin) {
  document.getElementById("auth-heading").textContent = isLogin ? "Login" : "Register";
  document.getElementById("login-form").classList.toggle("hidden", !isLogin);
  document.getElementById("register-form").classList.toggle("hidden", isLogin);
  clearAuthInputs();
}

function bindAuthEvents() {
  ["login-email", "login-password", "reg-name", "reg-email", "reg-password"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("focus", () => el.removeAttribute("readonly"));
  });

  document.getElementById("go-register").addEventListener("click", () => setAuthMode(false));
  document.getElementById("go-login").addEventListener("click", () => setAuthMode(true));
  document.getElementById("btn-auth-close").addEventListener("click", () => {
    const showingLogin = !document.getElementById("login-form").classList.contains("hidden");
    setAuthMode(!showingLogin);
  });

  document.getElementById("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errBox = document.getElementById("login-error");
    errBox.classList.add("hidden");
    try {
      const res = await api.login({
        email: document.getElementById("login-email").value.trim(),
        password: document.getElementById("login-password").value,
      });
      setToken(res.access_token);
      await enterAuthenticatedApp(res.user);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    }
  });

  document.getElementById("register-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errBox = document.getElementById("reg-error");
    errBox.classList.add("hidden");
    try {
      const res = await api.register({
        full_name: document.getElementById("reg-name").value.trim(),
        email: document.getElementById("reg-email").value.trim(),
        password: document.getElementById("reg-password").value,
        role: document.getElementById("reg-role").value,
      });
      setToken(res.access_token);
      await enterAuthenticatedApp(res.user);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    }
  });

  document.getElementById("btn-logout").addEventListener("click", async () => {
    if (state.session && state.session.status === "active") {
      try {
        await api.signoutLock(state.session.id);
      } catch {
        // proceed with signout
      }
      state.session = null;
    }
    setToken("");
    document.getElementById("arena-workspace").classList.add("hidden");
    document.getElementById("arena-launcher").classList.remove("hidden");
    setAuthMode(true);
    showAuthGate();
  });
}

function switchView(viewName) {
  document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.view === viewName));
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${viewName}`));
  const inWorkspace = viewName === "arena" && !document.getElementById("arena-workspace").classList.contains("hidden");
  document.body.classList.toggle("studio-mode", viewName === "evaluator" || viewName === "admin" || inWorkspace);
  if (viewName === "evaluator") loadEvaluator();
  if (viewName === "admin") renderAdminChallenges();
}

function bindNavigation() {
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  document.getElementById("btn-close-modal").addEventListener("click", async () => {
    document.getElementById("scorecard-modal").classList.add("hidden");
    if (state.pendingNextChallengeId) {
      const nextId = state.pendingNextChallengeId;
      state.pendingNextChallengeId = null;
      const nextSess = await api.startSession({ challenge_id: nextId, language: state.selectedLang });
      enterWorkspace(nextSess);
      return;
    }
    document.body.classList.remove("studio-mode");
    document.getElementById("arena-workspace").classList.add("hidden");
    document.getElementById("arena-launcher").classList.remove("hidden");
    stopProctorMonitoring();
    loadMyProgress();
  });

  document.getElementById("btn-close-diff").addEventListener("click", () => {
    document.getElementById("diff-modal").classList.add("hidden");
  });

  document.getElementById("btn-close-rubric").addEventListener("click", () => {
    document.getElementById("rubric-modal").classList.add("hidden");
  });

  document.getElementById("btn-close-usage-popup")?.addEventListener("click", () => {
    document.getElementById("usage-popup-modal").classList.add("hidden");
  });

  document.querySelectorAll("#eval-subtabs [data-eval-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchEvaluatorTab(btn.dataset.evalTab));
  });
}

function formatDuration(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0));
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  return mins > 0 ? `${mins}m ${rem}s` : `${rem}s`;
}

function switchEvaluatorTab(tab) {
  state.evalTab = tab;
  document.querySelectorAll("#eval-subtabs [data-eval-tab]").forEach((b) => b.classList.toggle("active", b.dataset.evalTab === tab));
  ["quick", "analytics", "leaderboard", "assistant"].forEach((key) => {
    document.getElementById(`eval-panel-${key}`)?.classList.toggle("hidden", key !== tab);
  });
  if (tab === "analytics") {
    requestAnimationFrame(() => resizeEvaluatorCharts());
  }
}

async function loadChallenges() {
  state.challenges = await api.listChallenges();
  renderAdminChallenges();
}

async function loadMyProgress() {
  const data = await api.mySessions();
  state.progressData = data;
  const p = data.progress;

  const pct = Math.min(100, Math.round((p.completed_count / Math.max(1, p.required_count)) * 100));
  document.getElementById("prog-count").textContent = `${p.completed_count} / ${p.required_count}`;
  document.getElementById("prog-fill").style.width = `${pct}%`;

  const termBanner = document.getElementById("terminated-banner");
  const compBanner = document.getElementById("completed-banner");
  if (p.is_terminated) {
    termBanner.classList.remove("hidden");
    document.getElementById("terminated-reason-text").textContent = p.terminated_reason;
    compBanner.classList.add("hidden");
  } else if (p.all_completed) {
    termBanner.classList.add("hidden");
    compBanner.classList.remove("hidden");
  } else {
    termBanner.classList.add("hidden");
    compBanner.classList.add("hidden");
  }

  renderSequentialSteps(data.steps);
}

function renderSequentialSteps(steps) {
  const stepper = document.getElementById("challenge-stepper");
  const list = document.getElementById("challenge-steps-list");
  if (!list) return;

  if (stepper) {
    stepper.innerHTML = steps
      .map((st) => {
        if (st.step_status === "completed") return `<span class="pill pill-blue">Challenge ${st.step} (${esc(st.difficulty)}): Submitted (${st.score ?? 0}/100)</span>`;
        if (st.step_status === "locked_signed_out") return `<span class="pill pill-muted">Challenge ${st.step}: Locked (${esc(st.lock_reason)})</span>`;
        if (st.step_status === "closed_terminated") return `<span class="pill verdict-bad">Challenge ${st.step}: Closed (Terminated)</span>`;
        if (st.step_status === "active" || st.step_status === "unlocked") return `<span class="pill pill-blue">Challenge ${st.step} (${esc(st.difficulty)} · ${Math.round(st.time_limit_sec / 60)}m): Ready</span>`;
        return `<span class="pill pill-muted">Challenge ${st.step} (${esc(st.difficulty)} · ${Math.round(st.time_limit_sec / 60)}m): Locked</span>`;
      })
      .join("");
  }

  const visibleSteps = steps.filter((st) => ["active", "unlocked", "locked_signed_out", "closed_terminated"].includes(st.step_status));
  const nextOrActive = visibleSteps.find((st) => st.step_status === "active" || st.step_status === "unlocked");
  const lockedHistory = visibleSteps.filter((st) => st.step_status === "locked_signed_out" || st.step_status === "closed_terminated");

  const cards = [];
  for (const st of lockedHistory) {
    const isClosed = st.step_status === "closed_terminated";
    cards.push(`
      <div class="step-card locked">
        <div>
          <span class="pill ${isClosed ? "verdict-bad" : "pill-muted"}">Challenge ${st.step} · ${esc(st.difficulty)} · ${isClosed ? "Closed" : "Locked"}</span>
          <h4>${esc(st.title)}</h4>
          <p>Reason: ${esc(st.lock_reason || "Closed")}</p>
        </div>
        <div><span class="pill ${isClosed ? "verdict-bad" : "pill-muted"}">${isClosed ? "Closed" : "Locked"}</span></div>
      </div>`);
  }

  if (nextOrActive) {
    const isActive = nextOrActive.step_status === "active";
    const mins = Math.round(nextOrActive.time_limit_sec / 60);
    cards.push(`
      <div class="step-card active-step">
        <div>
          <span class="pill pill-blue">Challenge ${nextOrActive.step} · ${esc(nextOrActive.difficulty)} · ${mins} min · ${nextOrActive.total_tests} Tests · ${nextOrActive.token_budget} Tokens</span>
          <h4>${esc(nextOrActive.title)}</h4>
          <p>${esc(nextOrActive.description)}</p>
        </div>
        <div>
          <button class="btn btn-primary btn-sm" ${isActive ? `data-resume-sid="${nextOrActive.active_session_id}"` : `data-start-cid="${nextOrActive.challenge_id}"`}>
            ${isActive ? "Resume" : "Start Challenge"}
          </button>
        </div>
      </div>`);
  }

  list.innerHTML = cards.length ? cards.join("") : `<div class="muted">No remaining challenges.</div>`;

  list.querySelectorAll("[data-start-cid]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const sess = await api.startSession({
        challenge_id: Number(btn.dataset.startCid),
        language: state.selectedLang,
      });
      enterWorkspace(sess);
    });
  });

  list.querySelectorAll("[data-resume-sid]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const sess = await api.getSession(Number(btn.dataset.resumeSid));
      enterWorkspace(sess);
    });
  });
}

function updateLivePresendMeter() {
  const txt = document.getElementById("prompt-input")?.value.trim() || "";
  const estTok = txt ? Math.max(1, Math.ceil(txt.length / 4)) : 0;
  document.getElementById("presend-tokens").textContent = `Est: ${estTok} tok`;
  const pill = document.getElementById("presend-clarity");
  if (!txt) {
    pill.className = "pill pill-muted";
    pill.textContent = "Clarity: --";
    return;
  }
  const hasTech = /(implement|deque|heap|window|cooldown|edge|empty|o\(|boundary|fix|bug|cycle|return)/i.test(txt);
  const words = txt.split(/\s+/).length;
  if (words >= 8 && hasTech) {
    pill.className = "pill pill-blue";
    pill.textContent = "Clarity: Optimal";
  } else if (words >= 4 && hasTech) {
    pill.className = "pill pill-blue";
    pill.textContent = "Clarity: Good";
  } else {
    pill.className = "pill pill-muted";
    pill.textContent = "Clarity: Low";
  }
}

function bindArenaEvents() {
  document.querySelectorAll("#lang-pills .lang-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll("#lang-pills .lang-pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      state.selectedLang = pill.dataset.lang;
    });
  });

  document.getElementById("btn-focus-mode").addEventListener("click", async () => {
    await enterFocusFullscreen();
  });

  const markPromptActivity = () => {
    state.activeActivityMode = "prompting";
    state.lastPromptActivityAt = Date.now();
    updateLivePresendMeter();
  };
  document.getElementById("prompt-input").addEventListener("input", markPromptActivity);
  document.getElementById("prompt-input").addEventListener("focus", markPromptActivity);
  document.getElementById("monaco-container")?.addEventListener("focusin", () => {
    state.activeActivityMode = "coding";
  });

  document.getElementById("ws-lang-select")?.addEventListener("change", async (ev) => {
    if (!state.session || state.session.status !== "active") return;
    const newLang = ev.target.value;
    const prevLang = state.session.language;
    if (newLang === prevLang) return;
    const currentCode = getEditorCode();
    state.codeByLang[prevLang] = currentCode;
    try {
      const updated = await api.switchLanguage(state.session.id, {
        language: newLang,
        code: currentCode,
        target_code: state.codeByLang[newLang] || "",
      });
      state.selectedLang = updated.language;
      state.session = updated;
      state.codeByLang[updated.language] = updated.current_code;
      document.querySelectorAll("#lang-pills .lang-pill").forEach((p) => p.classList.toggle("active", p.dataset.lang === updated.language));
      initEditor(
        "monaco-container",
        updated.current_code,
        updated.language,
        () => {
          state.activeActivityMode = "coding";
        },
        (msg) => {
          showFlagToast(msg);
          handleProctorViolation("clipboard_blocked", msg);
        }
      );
      showFlagToast(`Switched language to ${updated.language.toUpperCase()} — continue your test`);
      renderSessionState(updated);
    } catch (err) {
      ev.target.value = prevLang;
      alert(err.message);
    }
  });
  document.getElementById("btn-lint-prompt").addEventListener("click", handleLintPrompt);
  document.getElementById("btn-apply-compressed").addEventListener("click", () => {
    if (state.lastCompressedPrompt) {
      document.getElementById("prompt-input").value = state.lastCompressedPrompt;
      updateLivePresendMeter();
    }
  });
  document.getElementById("btn-send-prompt").addEventListener("click", handleSendPrompt);
  document.getElementById("btn-run-tests").addEventListener("click", handleRunTests);
  document.getElementById("btn-inject-bug").addEventListener("click", handleInjectBug);
  document.getElementById("btn-submit-final").addEventListener("click", () => handleSubmitSession(false));
  document.getElementById("btn-skip-challenge").addEventListener("click", handleSkipChallenge);

  document.getElementById("btn-rubric-info").addEventListener("click", () => {
    if (!state.session) return;
    const ch = state.session.challenge;
    const w = ch.rubric_weights || { prompt_quality: 40, prompt_improvement: 10, test_cases: 30, debug_tests: 20 };
    document.getElementById("rubric-modal-body").innerHTML = `
      <div class="rubric-row"><strong>Prompt Quality (${w.prompt_quality} pts):</strong> Clear, constraint-aware specs with low token waste.</div>
      <div class="rubric-row"><strong>Prompt Improvement (${w.prompt_improvement} pts):</strong> Incorporating test failures iteratively.</div>
      <div class="rubric-row"><strong>Test Cases (${w.test_cases} pts):</strong> Public & hidden test suite correctness.</div>
      <div class="rubric-row"><strong>Debug Tests (${w.debug_tests} pts):</strong> Resolving the Phase 2 injected defect.</div>
      <div class="muted">Required Function: <code>${esc(ch.function_name)}</code> · Language: ${esc(state.session.language.toUpperCase())}</div>
    `;
    document.getElementById("rubric-modal").classList.remove("hidden");
  });

  document.getElementById("btn-restore-rev").addEventListener("click", () => {
    const revId = Number(document.getElementById("revision-select").value);
    const rev = state.session?.revisions.find((r) => r.id === revId);
    if (rev) setEditorCode(rev.code_snapshot);
  });

  document.getElementById("btn-diff-rev").addEventListener("click", async () => {
    if (!state.session) return;
    const revId = Number(document.getElementById("revision-select").value);
    if (!revId) return;
    await api.autosave(state.session.id, { code: getEditorCode() });
    const res = await api.getDiff(state.session.id, revId);
    document.getElementById("diff-viewer-body").innerHTML = res.diff
      .map((line) => {
        if (line.startsWith("+") && !line.startsWith("+++")) return `<span class="diff-add">${esc(line)}</span>`;
        if (line.startsWith("-") && !line.startsWith("---")) return `<span class="diff-del">${esc(line)}</span>`;
        return `<span>${esc(line)}</span>\n`;
      })
      .join("");
    document.getElementById("diff-modal").classList.remove("hidden");
  });
}

function flushTimeDeltas() {
  const deltas = {
    coding_seconds_delta: state.pendingCodingSec,
    prompting_seconds_delta: state.pendingPromptingSec,
  };
  state.pendingCodingSec = 0;
  state.pendingPromptingSec = 0;
  return deltas;
}

function enterWorkspace(sess) {
  state.session = sess;
  state.codeByLang = { [sess.language]: sess.current_code };
  state.pendingCodingSec = 0;
  state.pendingPromptingSec = 0;
  state.activeActivityMode = "coding";
  state.lastPromptActivityAt = 0;
  document.body.classList.add("studio-mode");
  document.getElementById("arena-launcher").classList.add("hidden");
  document.getElementById("arena-workspace").classList.remove("hidden");
  document.getElementById("ws-challenge-title").textContent = `${sess.challenge.title} (${sess.challenge.difficulty})`;
  document.getElementById("ws-challenge-desc").textContent = sess.challenge.description;

  const langSel = document.getElementById("ws-lang-select");
  if (langSel) {
    const langs = sess.challenge.supported_languages || ["python", "javascript", "java", "c", "cpp"];
    const labels = { python: "Python", javascript: "JavaScript", java: "Java", c: "C", cpp: "C++" };
    langSel.innerHTML = langs.map((l) => `<option value="${l}">${labels[l] || l.toUpperCase()}</option>`).join("");
    langSel.value = sess.language;
  }

  document.getElementById("test-results-list").innerHTML = "";
  document.getElementById("test-summary-pill").textContent = "Ready";
  document.getElementById("btn-inject-bug").classList.add("hidden");
  updateLivePresendMeter();

  const stageEl = document.getElementById("ws-stage-pills");
  if (stageEl && state.challenges.length) {
    const curIdx = state.challenges.findIndex((c) => c.id === sess.challenge.id);
    stageEl.innerHTML = state.challenges
      .slice(0, 3)
      .map((c, idx) => `<span class="pill ${idx === curIdx ? "pill-blue" : "pill-muted"}">${idx + 1}·${esc(c.difficulty.slice(0, 3))}</span>`)
      .join("");
  }

  startProctorMonitoring(handleProctorViolation, showFlagToast);
  initEditor(
    "monaco-container",
    sess.current_code,
    sess.language,
    () => {
      state.activeActivityMode = "coding";
    },
    (msg) => {
      showFlagToast(msg);
      handleProctorViolation("clipboard_blocked", msg);
    }
  );
  startTimers(sess.remaining_sec ?? sess.challenge.time_limit_sec);
  renderSessionState(sess);
}

async function handleProctorViolation(eventType, details) {
  if (!state.session || state.session.status !== "active") return;
  try {
    const res = await api.recordIntegrity(state.session.id, eventType, details);
    if (!res.logged) return;
    state.session.flag_count = res.flag_count;
    updateFlagBadge(res.flag_count, res.max_flags);
    showFlagToast(`Flag ${res.flag_count}/${res.max_flags}: ${details}`);

    if (res.terminated) {
      clearInterval(state.timerInterval);
      clearInterval(state.autosaveInterval);
      stopProctorMonitoring();
      document.getElementById("arena-workspace").classList.add("hidden");
      document.getElementById("arena-launcher").classList.remove("hidden");
      await loadMyProgress();
      showTerminatedModal(res.terminated_reason);
    }
  } catch {
    // ignore
  }
}

function updateFlagBadge(count, maxFlags = 15) {
  const el = document.getElementById("flag-counter-pill");
  const fill = document.getElementById("flag-fill");
  if (el) {
    el.textContent = `Flags: ${count} / ${maxFlags}`;
    el.className = `flag-badge ${count > 10 ? "danger" : count >= 5 ? "warn" : ""}`;
  }
  if (fill) {
    fill.style.width = `${Math.min(100, Math.round((count / maxFlags) * 100))}%`;
    fill.style.background = count > 10 ? "#E11D48" : count >= 5 ? "#EA9D00" : "#3C2CDA";
  }
}

function showFlagToast(msg) {
  const t = document.getElementById("flag-toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(t._hideTimer);
  t._hideTimer = setTimeout(() => t.classList.add("hidden"), 3500);
}

function showTerminatedModal(reason) {
  document.getElementById("modal-title").textContent = "Assessment Terminated";
  document.getElementById("modal-scorecard-body").innerHTML = `
    <div class="score-hero" style="color:var(--hex-danger)">DISQUALIFIED</div>
    <div class="rubric-row">${esc(reason)}</div>
  `;
  document.getElementById("scorecard-modal").classList.remove("hidden");
}

function startTimers(totalSec) {
  clearInterval(state.timerInterval);
  clearInterval(state.autosaveInterval);
  state.remainingSec = totalSec;

  const paintTimer = () => {
    const m = String(Math.floor(state.remainingSec / 60)).padStart(2, "0");
    const s = String(state.remainingSec % 60).padStart(2, "0");
    document.getElementById("session-timer").textContent = `${m}:${s}`;
    if (state.session && state.session.status === "active") {
      if (state.aiBusy || state.activeActivityMode === "prompting" || Date.now() - state.lastPromptActivityAt < 4000) {
        state.pendingPromptingSec += 1;
      } else {
        state.pendingCodingSec += 1;
      }
    }
    if (state.remainingSec <= 0) {
      clearInterval(state.timerInterval);
      if (state.session && state.session.status === "active") {
        handleSubmitSession(true);
      }
      return;
    }
    state.remainingSec -= 1;
  };
  paintTimer();
  state.timerInterval = setInterval(paintTimer, 1000);

  state.autosaveInterval = setInterval(async () => {
    if (!state.session || state.session.status !== "active") return;
    try {
      const deltas = flushTimeDeltas();
      await api.autosave(state.session.id, { code: getEditorCode(), ...deltas });
      document.getElementById("autosave-status").textContent = `Saved ${new Date().toLocaleTimeString()}`;
    } catch {
      document.getElementById("autosave-status").textContent = "Retrying...";
    }
  }, 15000);
}

function maybeShowUsagePopup(sessId, pct, tm) {
  if (!state.usagePopupShown[sessId]) {
    state.usagePopupShown[sessId] = { half: false, critical: false };
  }
  const tracker = state.usagePopupShown[sessId];
  const modal = document.getElementById("usage-popup-modal");
  const titleEl = document.getElementById("usage-popup-title");
  const bodyEl = document.getElementById("usage-popup-body");
  if (!modal || !titleEl || !bodyEl) return;

  if (pct >= 90 && !tracker.critical) {
    tracker.critical = true;
    tracker.half = true;
    titleEl.style.color = "var(--hex-danger)";
    titleEl.textContent = "Critical Alert: 90% Token Usage Reached";
    bodyEl.innerHTML = `
      <div class="rubric-row" style="border-left:3px solid var(--hex-danger);">
        <strong>${Math.round(pct)}% of Prompt Budget Used (${tm.used.toLocaleString()} / ${tm.budget.toLocaleString()} tokens)</strong>
        <p style="margin:6px 0 0;">Usage indicators have turned red. Remaining: ${tm.remaining.toLocaleString()} tokens.</p>
      </div>
    `;
    modal.classList.remove("hidden");
  } else if (pct >= 50 && pct < 90 && !tracker.half) {
    tracker.half = true;
    titleEl.style.color = "var(--hex-gold)";
    titleEl.textContent = "Usage Notice: 50% Token Budget Reached";
    bodyEl.innerHTML = `
      <div class="rubric-row" style="border-left:3px solid var(--hex-gold);">
        <strong>${Math.round(pct)}% of Prompt Budget Used (${tm.used.toLocaleString()} / ${tm.budget.toLocaleString()} tokens)</strong>
        <p style="margin:6px 0 0;">Keep your prompts structured and use Compress to conserve remaining tokens.</p>
      </div>
    `;
    modal.classList.remove("hidden");
  }
}

function renderSessionState(sess) {
  state.session = sess;
  const tm = sess.token_metrics;
  updateFlagBadge(sess.flag_count || 0, sess.max_flags || 15);

  const phaseEl = document.getElementById("phase-badge");
  if (sess.phase === "bug_injected") {
    phaseEl.textContent = "02 · DEBUG";
    phaseEl.classList.add("bug");
    document.getElementById("bug-alert-card").classList.remove("hidden");
    document.getElementById("bug-alert-desc").textContent = sess.challenge.bug_description || "Defect injected.";
    document.getElementById("btn-inject-bug").classList.add("hidden");
  } else {
    phaseEl.textContent = "01 · BUILD";
    phaseEl.classList.remove("bug");
    document.getElementById("bug-alert-card").classList.add("hidden");
  }

  const pct = Math.min(100, tm.usage_pct);
  const isCritical = pct >= 90;
  const isHalf = pct >= 50 && pct < 90;
  const ring = document.getElementById("token-ring");
  ring.style.strokeDashoffset = String(314 - (314 * pct) / 100);
  ring.style.stroke = isCritical ? "#E11D48" : isHalf ? "#EA9D00" : "#3C2CDA";

  document.querySelector(".ws-tel-center")?.classList.toggle("usage-critical", isCritical);
  document.querySelector(".token-meter-card")?.classList.toggle("usage-critical", isCritical);
  document.getElementById("presend-tokens")?.classList.toggle("usage-critical-pill", isCritical);

  document.getElementById("token-pct-label").textContent = `${Math.round(pct)}%`;
  document.getElementById("token-remaining").textContent = tm.remaining.toLocaleString();
  document.getElementById("token-used-budget").textContent = `${tm.used.toLocaleString()} / ${tm.budget.toLocaleString()}`;
  document.getElementById("token-saved").textContent = `${tm.saved.toLocaleString()} (${tm.savings_pct}%)`;

  const warnBox = document.getElementById("token-warning-banner");
  if (isCritical) {
    warnBox.className = "token-alert critical";
    warnBox.textContent = "CRITICAL: >=90% budget used.";
  } else if (isHalf) {
    warnBox.className = "token-alert";
    warnBox.textContent = "ALERT: >=50% budget used.";
  } else {
    warnBox.className = "token-alert hidden";
  }

  maybeShowUsagePopup(sess.id, pct, tm);

  renderTokenSparkline(sess.interactions);

  const chatBox = document.getElementById("chat-messages");
  chatBox.innerHTML = sess.interactions
    .map(
      (i) => `
      <div class="msg-bubble msg-user">
        <div>${esc(i.user_prompt)}</div>
        <div class="msg-meta">T${i.turn_number} · ${i.optimized_tokens} tok</div>
      </div>
      <div class="msg-bubble msg-ai ${i.model === "guardrail" ? "rejected" : ""}">
        <div>${formatStructuredAiMessage(i.ai_response)}</div>
        <div class="msg-meta">${i.latency_ms}ms</div>
      </div>`
    )
    .join("");
  chatBox.scrollTop = chatBox.scrollHeight;

  if (sess.interactions.length) {
    const last = sess.interactions[sess.interactions.length - 1];
    document.getElementById("efficiency-hint-text").textContent = last.efficiency_hint || "Keep prompts concise.";
  }

  document.getElementById("revision-select").innerHTML = sess.revisions
    .map((r, idx) => `<option value="${r.id}">Rev ${idx + 1}: ${esc(r.source)}</option>`)
    .reverse()
    .join("");
}

async function handleLintPrompt() {
  const prompt = document.getElementById("prompt-input").value.trim();
  if (!prompt || !state.session) return;
  const res = await api.lintPrompt(state.session.id, prompt);
  state.lastCompressedPrompt = res.compressed_prompt;
  document.getElementById("lint-preview").classList.remove("hidden");
  document.getElementById("lint-tokens-info").textContent = `${res.original_tokens} -> ${res.compressed_tokens} tok`;
  document.getElementById("lint-hints-text").textContent = res.hints.join(" ");
}

async function handleSendPrompt() {
  const input = document.getElementById("prompt-input");
  const prompt = input.value.trim();
  if (!prompt || !state.session) return;

  const btn = document.getElementById("btn-send-prompt");
  btn.disabled = true;
  btn.textContent = "...";
  state.aiBusy = true;
  try {
    const deltas = flushTimeDeltas();
    const res = await api.sendChat(state.session.id, {
      prompt,
      provider: "assistant",
      current_code: getEditorCode(),
      use_optimization: document.getElementById("opt-toggle").checked,
      ...deltas,
    });
    input.value = "";
    updateLivePresendMeter();
    document.getElementById("lint-preview").classList.add("hidden");
    renderSessionState(res.session);
    if (!res.latest_interaction?.strict_rejected && res.session.current_code) {
      setEditorCode(res.session.current_code);
    }
  } catch (err) {
    alert(err.message);
  } finally {
    state.aiBusy = false;
    btn.disabled = false;
    btn.textContent = "Send";
  }
}

async function handleRunTests() {
  if (!state.session) return;
  const res = await api.runTests(state.session.id, getEditorCode(), state.session.bug_injected, flushTimeDeltas());
  const pill = document.getElementById("test-summary-pill");
  const allOk = res.total > 0 && res.passed === res.total;
  pill.className = `pill ${allOk ? "pill-blue" : "pill-muted"}`;
  pill.textContent = `${res.passed} / ${res.total} Passed`;

  document.getElementById("test-results-list").innerHTML = res.results
    .map(
      (r) => `
      <div class="test-item ${r.passed ? "" : "fail"}">
        <div>
          <strong>${r.is_debug ? "[DEBUG] " : ""}${esc(r.name)}</strong>
          ${r.error ? `<div class="muted">${esc(r.error)}</div>` : ""}
        </div>
        <span>${r.passed ? "PASS" : "FAIL"} · ${r.runtime_ms}ms</span>
      </div>`
    )
    .join("");

  if (res.ready_for_bug_injection) {
    document.getElementById("btn-inject-bug").classList.remove("hidden");
  }
}

async function handleInjectBug() {
  if (!state.session) return;
  const res = await api.injectBug(state.session.id);
  renderSessionState(res.session);
  setEditorCode(res.session.current_code);
  await handleRunTests();
}

async function handleSkipChallenge() {
  if (!state.session || state.session.status !== "active") return;
  if (!confirm("Skip & Lock this challenge at 0 and advance to the next challenge? You cannot return.")) return;
  clearInterval(state.timerInterval);
  clearInterval(state.autosaveInterval);
  const res = await api.skipChallenge(state.session.id);
  if (res.next_challenge_id) {
    const nextSess = await api.startSession({ challenge_id: res.next_challenge_id, language: state.selectedLang });
    enterWorkspace(nextSess);
  } else {
    document.body.classList.remove("studio-mode");
    document.getElementById("arena-workspace").classList.add("hidden");
    document.getElementById("arena-launcher").classList.remove("hidden");
    stopProctorMonitoring();
    loadMyProgress();
  }
}

async function handleSubmitSession(autoTimeout = false) {
  if (!state.session) return;
  const btn = document.getElementById("btn-submit-final");
  btn.disabled = true;
  btn.textContent = autoTimeout ? "Time Up..." : "Submitting...";
  try {
    const res = await api.submitSession(state.session.id, getEditorCode(), autoTimeout, flushTimeDeltas());
    clearInterval(state.timerInterval);
    clearInterval(state.autosaveInterval);
    stopProctorMonitoring();
    state.pendingNextChallengeId = res.next_challenge_id || null;
    document.getElementById("btn-close-modal").textContent = state.pendingNextChallengeId ? "Next Challenge →" : "Finish Assessment";
    showScorecardModal(res.scorecard);
  } finally {
    btn.disabled = false;
    btn.textContent = "Submit";
  }
}

function showScorecardModal(sc) {
  const exp = sc.explanation || {};
  const dna = (exp.prompt_dna || []).map((t) => `<span class="pill pill-blue">${esc(t)}</span>`).join("");
  document.getElementById("modal-title").textContent = "Challenge Scorecard";
  document.getElementById("modal-scorecard-body").innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <div class="score-hero">${sc.total_score} / 100</div>
      <span class="pill pill-blue" style="font-size:0.9rem;">${esc(exp.efficiency_tier || "A-Tier")}</span>
    </div>
    <div class="dna-pills" style="margin-bottom:12px;">${dna}</div>
    <div class="rubric-row"><strong>Prompt Quality (${sc.prompt_quality_score}/40):</strong> ${esc(exp.prompt_quality)}</div>
    <div class="rubric-row"><strong>Prompt Improvement (${sc.prompt_improvement_score}/10):</strong> ${esc(exp.prompt_improvement)}</div>
    <div class="rubric-row"><strong>Test Cases (${sc.test_cases_score}/30):</strong> ${esc(exp.test_cases)}</div>
    <div class="rubric-row"><strong>Debug Tests (${sc.debug_tests_score}/20):</strong> ${esc(exp.debug_tests)}</div>
    <div class="muted">Context Savings: ${sc.token_efficiency_pct}% · Cost: $${sc.estimated_cost_usd}</div>
  `;
  document.getElementById("scorecard-modal").classList.remove("hidden");
}

function updateRoiProjection() {
  const slider = document.getElementById("roi-slider");
  if (!slider) return;
  const scale = Number(slider.value);
  document.getElementById("roi-scale-label").textContent = scale.toLocaleString();
  const avgSavedPerCand = state.candidatesCache.length
    ? state.candidatesCache.reduce((acc, c) => acc + c.tokens_saved, 0) / state.candidatesCache.length
    : 1200;
  const projTokens = Math.round(avgSavedPerCand * scale);
  const projUsd = ((projTokens / 1_000_000) * 0.35).toFixed(2);
  document.getElementById("roi-tokens-saved").textContent = projTokens.toLocaleString();
  document.getElementById("roi-cost-saved").textContent = `$${projUsd}`;
}

document.getElementById("roi-slider")?.addEventListener("input", updateRoiProjection);

function renderQuickAnalysis(data) {
  const bestList = document.getElementById("eval-best-suited-list");
  const qTimeList = document.getElementById("eval-question-time-list");
  const cardsBox = document.getElementById("eval-candidate-cards");
  if (!bestList || !qTimeList || !cardsBox) return;

  const profiles = data.candidate_profiles || [];
  const qStats = data.question_time_stats || [];

  if (!profiles.length) {
    bestList.innerHTML = `<div class="muted">No evaluated candidates yet.</div>`;
    cardsBox.innerHTML = `<div class="muted">No candidate sessions recorded yet.</div>`;
  } else {
    bestList.innerHTML = profiles
      .slice(0, 5)
      .map(
        (p) => `
      <div class="suited-item ${p.is_best_suited ? "highlight" : ""}">
        <div>
          <strong>${esc(p.candidate_name)}</strong>
          <div class="muted-sm">${esc(p.suitability_reason)}</div>
        </div>
        <div style="display:flex;gap:8px;align-items:center;">
          <span class="pill ${p.is_best_suited ? "verdict-strong" : p.best_suited_label === "Not Suited" ? "verdict-bad" : "verdict-hire"}">${esc(p.best_suited_label)}</span>
          <strong>${p.avg_score}/100</strong>
        </div>
      </div>`
      )
      .join("");

    cardsBox.innerHTML = profiles
      .map(
        (p) => `
      <div class="cand-summary-card ${p.is_best_suited ? "best-card" : ""}">
        <div class="cand-card-head">
          <div>
            <strong>${esc(p.candidate_name)}</strong>
            <div class="muted-sm">${esc(p.candidate_email)}</div>
          </div>
          <span class="pill ${p.is_best_suited ? "verdict-strong" : p.best_suited_label === "Not Suited" ? "verdict-bad" : "verdict-hire"}">${esc(p.best_suited_label)}</span>
        </div>

        <div class="cand-card-stats">
          <div class="cand-stat-box"><span>Avg Score</span><strong>${p.avg_score}/100</strong></div>
          <div class="cand-stat-box"><span>Code Time</span><strong>${formatDuration(p.total_coding_seconds)}</strong></div>
          <div class="cand-stat-box"><span>Prompt Time</span><strong>${formatDuration(p.total_prompting_seconds)}</strong></div>
          <div class="cand-stat-box"><span>Flags</span><strong>${p.total_flags}</strong></div>
        </div>

        <div class="cand-effort-note">
          <div><strong>Most Coding Time:</strong> ${esc(p.most_coding_question)} (${formatDuration(p.most_coding_seconds)})</div>
          <div><strong>Most Prompting Time:</strong> ${esc(p.most_prompting_question)} (${formatDuration(p.most_prompting_seconds)})</div>
        </div>

        <table class="cand-q-mini-table">
          <thead><tr><th>Question</th><th>Code</th><th>Prompt</th><th>Prompts</th><th>Score</th></tr></thead>
          <tbody>
            ${p.questions
              .map(
                (q) => `
              <tr>
                <td>${esc(q.difficulty)}: ${esc(q.challenge_title.split(":").pop().trim().slice(0, 22))}</td>
                <td>${formatDuration(q.coding_seconds)}</td>
                <td>${formatDuration(q.prompting_seconds)}</td>
                <td>${q.prompt_turns}</td>
                <td><strong>${q.total_score}</strong></td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>`
      )
      .join("");
  }

  qTimeList.innerHTML = qStats.length
    ? qStats
        .map(
          (q) => `
        <div class="qtime-item ${q.is_highest_total ? "peak" : ""}">
          <div>
            <span class="pill pill-blue">${esc(q.difficulty)}</span>
            <strong style="margin-left:6px;">${esc(q.short_title)}</strong>
            <div class="muted-sm">${q.attempts} attempt(s) · Total Code: ${formatDuration(q.total_coding_seconds)} · Total Prompt: ${formatDuration(q.total_prompting_seconds)}</div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            ${q.is_highest_coding ? `<span class="pill pill-blue">Peak Code Time</span>` : ""}
            ${q.is_highest_prompting ? `<span class="pill verdict-review">Peak Prompt Time</span>` : ""}
          </div>
        </div>`
        )
        .join("")
    : `<div class="muted">No question timing telemetry yet.</div>`;
}

async function loadEvaluator() {
  try {
    const data = await api.getScorecards();
    state.evaluatorData = data;
    state.candidatesCache = data.candidates;
    const s = data.summary;

    document.getElementById("eval-kpis").innerHTML = `
      <div class="surface-card kpi-card"><span>Evaluated Sessions</span><strong>${s.total_candidates}</strong></div>
      <div class="surface-card kpi-card"><span>Best Suited Candidates</span><strong>${s.best_suited_count || 0} / ${s.unique_candidates || 0}</strong></div>
      <div class="surface-card kpi-card"><span>Avg Score</span><strong>${s.avg_score} / 100</strong></div>
      <div class="surface-card kpi-card"><span>Code / Prompt Split</span><strong>${formatDuration(s.total_coding_seconds)} / ${formatDuration(s.total_prompting_seconds)}</strong></div>
    `;
    updateRoiProjection();
    renderQuickAnalysis(data);
    renderQuestionTimeChart(data.question_time_stats || []);
    renderChallengeFunnelChart(data.challenge_funnel || []);
    renderViolationsChart(data.violation_counts || {});
    renderLeaderboardRows();
    if (data.candidates.length) {
      renderQuadrantChart(data.candidates, inspectCandidate);
      inspectCandidate(data.candidates[0].session_id);
    }
  } catch {
    // Non-evaluator
  }
}

function verdictClass(v) {
  if (v === "Strong Hire") return "verdict-strong";
  if (v === "Hire") return "verdict-hire";
  if (v === "Needs Review") return "verdict-review";
  return "verdict-bad";
}

function renderLeaderboardRows() {
  const tbody = document.querySelector("#scorecards-table tbody");
  let list = state.candidatesCache || [];
  if (state.evalFilter === "hire") list = list.filter((c) => c.verdict === "Strong Hire" || c.verdict === "Hire");
  if (state.evalFilter === "review") list = list.filter((c) => c.verdict === "Needs Review");
  if (state.evalFilter === "flagged") list = list.filter((c) => c.verdict === "Locked" || c.verdict === "Disqualified");

  if (!list.length) {
    tbody.innerHTML = `<tr><td colspan="13" class="muted">No matching submissions.</td></tr>`;
    return;
  }

  const medals = ["🥇", "🥈", "🥉"];
  tbody.innerHTML = list
    .map(
      (c, idx) => `
      <tr data-sid="${c.session_id}">
        <td>${medals[idx] || `#${idx + 1}`}</td>
        <td><strong>${esc(c.candidate_name)}</strong></td>
        <td>${esc(c.challenge_title)}</td>
        <td><span class="pill ${verdictClass(c.verdict)}">${esc(c.verdict)}</span></td>
        <td><span class="pill pill-blue">${esc(c.explanation?.efficiency_tier || "-")}</span></td>
        <td>${c.flag_count}/15</td>
        <td>${formatDuration(c.coding_seconds)}</td>
        <td>${formatDuration(c.prompting_seconds)}</td>
        <td>${c.prompt_quality_score}</td>
        <td>${c.prompt_improvement_score}</td>
        <td>${c.test_cases_score}</td>
        <td>${c.debug_tests_score}</td>
        <td><strong>${c.total_score}</strong></td>
      </tr>`
    )
    .join("");

  tbody.querySelectorAll("tr").forEach((tr) => {
    tr.addEventListener("click", () => inspectCandidate(Number(tr.dataset.sid)));
  });
}

document.querySelectorAll("#eval-filter-pills .lang-pill").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#eval-filter-pills .lang-pill").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.evalFilter = btn.dataset.filter;
    renderLeaderboardRows();
  });
});

function renderFlightReplay() {
  const replay = state.replayData;
  if (!replay) return;
  const cand = state.candidatesCache.find((c) => c.session_id === replay.session_id);
  const exp = cand?.explanation || {};
  const dna = (exp.prompt_dna || []).map((t) => `<span class="pill pill-blue">${esc(t)}</span>`).join("");

  const frames = [
    ...replay.interactions.map((i) => ({
      title: `Turn ${i.turn_number} [${i.phase}]`,
      body: i.user_prompt,
      meta: `${i.raw_tokens} -> ${i.optimized_tokens} tok (saved ${i.tokens_saved})`,
    })),
    ...replay.revisions.map((r, idx) => ({
      title: `Revision ${idx + 1}: ${r.source}`,
      body: r.code_snapshot.slice(0, 240),
      meta: `${r.tests_passed}/${r.tests_total} tests · ${r.note}`,
    })),
  ];

  const activeIdx = Math.max(0, Math.min(state.flightIndex, Math.max(0, frames.length - 1)));
  state.flightIndex = activeIdx;

  document.getElementById("replay-content").innerHTML = `
    <div class="replay-step">
      <strong>Time & Prompt DNA</strong>
      <div class="muted">Coding: ${formatDuration(replay.coding_seconds)} · Prompting: ${formatDuration(replay.prompting_seconds)}</div>
      <div class="dna-pills">${dna}</div>
      <div style="margin-top:6px;">• Quality: ${esc(exp.prompt_quality)}</div>
      <div>• Improvement: ${esc(exp.prompt_improvement)}</div>
    </div>
    ${frames
      .map(
        (f, idx) => `
      <div class="replay-step ${idx === activeIdx ? "active-frame" : ""}">
        <strong>${esc(f.title)}</strong>
        <div>${esc(f.body)}</div>
        <div class="muted">${esc(f.meta)}</div>
      </div>`
      )
      .join("")}
    <div class="replay-step">
      <strong>Integrity (${replay.integrity_logs.length})</strong>
      ${replay.integrity_logs.map((l) => `<div class="muted">• ${esc(l.event_type)}: ${esc(l.details)}</div>`).join("")}
    </div>
  `;
}

async function inspectCandidate(sessionId) {
  clearInterval(state.flightTimer);
  const cand = state.candidatesCache.find((c) => c.session_id === sessionId);
  if (cand) renderRubricChart(cand, state.candidatesCache);
  state.replayData = await api.getReplay(sessionId);
  state.flightIndex = 0;
  renderFlightReplay();
}

document.getElementById("btn-flight-prev")?.addEventListener("click", () => {
  state.flightIndex = Math.max(0, state.flightIndex - 1);
  renderFlightReplay();
});
document.getElementById("btn-flight-next")?.addEventListener("click", () => {
  state.flightIndex += 1;
  renderFlightReplay();
});
document.getElementById("btn-flight-play")?.addEventListener("click", () => {
  if (state.flightTimer) {
    clearInterval(state.flightTimer);
    state.flightTimer = null;
    document.getElementById("btn-flight-play").textContent = "▶ Play";
    return;
  }
  document.getElementById("btn-flight-play").textContent = "❚❚ Pause";
  state.flightTimer = setInterval(() => {
    const total = (state.replayData?.interactions.length || 0) + (state.replayData?.revisions.length || 0);
    if (!total || state.flightIndex >= total - 1) {
      clearInterval(state.flightTimer);
      state.flightTimer = null;
      document.getElementById("btn-flight-play").textContent = "▶ Play";
      return;
    }
    state.flightIndex += 1;
    renderFlightReplay();
  }, 1300);
});

document.getElementById("btn-refresh-eval")?.addEventListener("click", loadEvaluator);
document.getElementById("btn-export-excel")?.addEventListener("click", () => {
  window.location.href = api.excelExportUrl();
});

function bindEvaluatorAssistant() {
  const form = document.getElementById("eval-ai-form");
  const input = document.getElementById("eval-ai-input");
  if (!form || !input) return;

  async function runQuery(question) {
    const resBox = document.getElementById("eval-ai-result");
    const btn = document.getElementById("btn-eval-ask");
    btn.disabled = true;
    btn.textContent = "Querying...";
    try {
      const data = await api.askEvaluatorAssistant(question);
      resBox.classList.remove("hidden");
      const metricsHtml = (data.metrics || [])
        .map((m) => `<div class="eval-ai-metric"><span>${esc(m.label)}:</span><strong>${esc(m.value)}</strong></div>`)
        .join("");
      const itemsHtml = (data.items || [])
        .map(
          (it) => `
          <div class="eval-ai-item">
            <h4>${esc(it.title)}</h4>
            ${(it.details || []).map((d) => `<div>• ${esc(d)}</div>`).join("")}
          </div>`
        )
        .join("");
      resBox.innerHTML = `
        <strong>${esc(data.headline)}</strong>
        <div class="eval-ai-metrics">${metricsHtml}</div>
        <div class="eval-ai-items">${itemsHtml}</div>
      `;
    } catch (err) {
      resBox.classList.remove("hidden");
      resBox.innerHTML = `<div class="muted">${esc(err.message)}</div>`;
    } finally {
      btn.disabled = false;
      btn.textContent = "Ask Assistant";
    }
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const q = input.value.trim();
    if (q) await runQuery(q);
  });

  document.querySelectorAll(".eval-q-chip").forEach((chip) => {
    chip.addEventListener("click", async () => {
      input.value = chip.dataset.eq;
      await runQuery(chip.dataset.eq);
    });
  });
}

function bindAdminEvents() {
  document.getElementById("btn-refresh-admin").addEventListener("click", loadChallenges);
  document.getElementById("create-challenge-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    let tests = [];
    try {
      tests = JSON.parse(fd.get("test_cases_json"));
    } catch {
      alert("Invalid Test Cases JSON");
      return;
    }
    await api.createChallenge({
      title: fd.get("title"),
      slug: fd.get("slug"),
      function_name: fd.get("function_name"),
      difficulty: fd.get("difficulty"),
      token_budget: Number(fd.get("token_budget")),
      time_limit_sec: Number(fd.get("time_limit_sec")),
      description: fd.get("description"),
      starter_code: fd.get("starter_code"),
      reference_solution: fd.get("reference_solution"),
      bug_target: fd.get("bug_target"),
      bug_replacement: fd.get("bug_replacement"),
      bug_description: fd.get("bug_description"),
      test_cases: tests,
    });
    e.target.reset();
    await loadChallenges();
    alert("Saved.");
  });
}

function renderAdminChallenges() {
  const container = document.getElementById("admin-challenges-list");
  if (!container) return;
  container.innerHTML = state.challenges
    .map(
      (c) => `
      <div class="admin-ch-item">
        <h4>${esc(c.title)} <span class="pill pill-blue">${esc(c.difficulty)}</span></h4>
        <div class="admin-ch-meta">
          <span>Fn: <code>${esc(c.function_name)}</code></span>
          <span>${c.total_test_count} Tests (${c.debug_test_count} Debug)</span>
        </div>
        <div class="admin-inline-edit">
          <label>Budget <input type="number" id="bud-${c.id}" value="${c.token_budget}" /></label>
          <label>Time (s) <input type="number" id="tim-${c.id}" value="${c.time_limit_sec}" /></label>
          <button class="btn btn-outline btn-sm" data-save-ch="${c.id}">Update</button>
        </div>
      </div>`
    )
    .join("");

  container.querySelectorAll("[data-save-ch]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = Number(btn.dataset.saveCh);
      await api.updateChallenge(id, {
        token_budget: Number(document.getElementById(`bud-${id}`).value),
        time_limit_sec: Number(document.getElementById(`tim-${id}`).value),
      });
      await loadChallenges();
      btn.textContent = "Saved";
      setTimeout(() => (btn.textContent = "Update"), 1200);
    });
  });
}

boot();
