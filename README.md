# MavPulse · Hexaware Mavericks Rise & Shine

> **AI-Assisted Coding Assessment, Prompt-Telemetry & Integrity Evaluation Platform**

**MavPulse** evaluates engineering talent on *how effectively and responsibly they collaborate with AI*—not just whether their final code passes unit tests. Candidates solve a continuous multi-challenge sequence combining problem solving and real-world fault debugging inside a proctored browser workspace, while evaluators receive automated 100-point rubric scorecards, prompt-quality telemetry, token-efficiency analytics, and an interactive AI database analyst.

---

## Key Capabilities

### Candidate Assessment Studio
- **Continuous 3-Challenge Sequence:** Seamless progression across timed coding challenges with **Phase 1 (Solution Build)** and **Phase 2 (Fault Debugging)** stages. Once a challenge is submitted, skipped & locked, timed out, or closed by sign-out, progression moves forward cleanly with no backtracking.
- **Multi-Language Code Execution:** Integrated Monaco code editor with isolated test runner support for **Python**, **JavaScript (Node.js)**, **Java**, **C**, and **C++**, running visible and hidden test assertions with instant feedback and before/after code diffs.
- **Scoped AI Coding Assistant:** Context-aware AI assistant powered by **Gemini** and **Groq** with configurable fallback, plus guardrails that guide problem solving and reject blanket "solve the entire challenge for me" requests.
- **Live Prompt Lint & Token Telemetry:** Pre-send prompt lint preview, live token budget gauge, token-efficiency sparkline, and **Prompt IQ** compression comparison so candidates write concise, high-signal prompts.

### Proctoring & Assessment Integrity
- **Zero-Media Browser Proctoring:** Engineered for restricted or VM environments (no camera or microphone required).
- **Clipboard & Context Lock:** Copy, cut, paste, and context menu actions are disabled throughout active coding challenges with immediate violation alerts.
- **Activity Monitoring:** Tab switches, window focus loss, large external pastes, mid-challenge sign-outs, skips, and time expirations are logged automatically.
- **Automatic Termination Policy:** Exceeding **15 proctoring flags** immediately terminates the assessment and locks all remaining challenges as closed.

### Evaluator & Hiring Manager Dashboard
- **Evaluator AI Analyst:** Natural-language assistant that queries live assessment records directly for attendance counts, prompts submitted per candidate, test-case pass rates, token consumption, and proctoring locks.
- **Automated 100-Point Rubric & Verdicts:** Evaluates candidates across **Prompt Quality (PQ)**, **Prompt Efficiency / Intelligence (PI)**, **Automated Tests**, and **Debugging**, issuing hiring verdicts (*Strong Hire*, *Hire*, *Needs Review*, *Locked / Disqualified*).
- **Interactive Visual Analytics (Apache ECharts):**
  - *Score vs. Token Efficiency* quadrant scatter plot
  - *Skill Radar vs. Cohort* comparison per selected candidate
  - *Challenge Funnel (Submitted vs. Locked)*
  - *Proctoring Violation Breakdown*
- **Flight Recorder & Audit:** Step-by-step playback of every candidate prompt, compressed variant, AI interaction, test run, and flag timestamp.
- **Scale ROI Simulator & Excel Export:** Project token savings and cost avoidance across cohorts (50 to 5,000 candidates) and export full scorecards as formatted `.xlsx` workbooks.
- **Challenge Studio (Admin / Evaluator):** Create coding challenges, customize language starter templates and reference solutions, and adjust time budgets live.

---

## Technology Stack

- **Backend & API:** Python, FastAPI, Uvicorn, SQLAlchemy, PyJWT
- **Database:** MySQL (`PyMySQL`) for local and managed cloud deployments, with serverless SQLite fallback when needed
- **AI & Telemetry:** Google GenAI (`google-genai`), Groq SDK (`groq`), `tiktoken` token counting
- **Frontend UI:** Responsive HTML5/CSS3 glassmorphism UI, Monaco Editor, Apache ECharts, WebSockets + serverless polling fallback
- **Reporting:** OpenPyXL (`.xlsx` multi-sheet export)

---

## Environment Configuration

Create a `.env` file (or configure Environment Variables in your hosting provider) using these settings:

| Variable | Description | Default / Example |
|---|---|---|
| `JWT_SECRET` | Secret key used to sign session tokens | Strong random string |
| `JWT_EXPIRE_MINUTES` | Session expiration duration | `720` |
| `MYSQL_HOST` / `MYSQL_PORT` | Local MySQL server host & port | `localhost` / `3306` |
| `MYSQL_USER` / `MYSQL_PASSWORD` / `MYSQL_DB` | Local MySQL credentials & schema | `mavcode_ai` |
| `DATABASE_URL` | Full cloud SQLAlchemy URL (overrides local MySQL vars) | `mysql+pymysql://user:pass@host:3306/mavcode_ai?charset=utf8mb4` |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | Google Gemini credentials & model | `gemini-2.5-flash` |
| `GROQ_API_KEY` / `GROQ_MODEL` | Groq credentials & model | `llama-3.3-70b-versatile` |
| `SANDBOX_TIMEOUT_SEC` | Execution timeout per test run (seconds) | `5` |
| `DEMO_FALLBACK` | Graceful local/offline AI response fallback when API keys are omitted | `true` |

---

## Getting Started

### Local Development
1. Start MySQL 8 locally (default schema `mavcode_ai` is auto-created on startup).
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Configure `.env` with your database credentials and optional AI API keys.
4. Launch the application:
   ```bash
   python run.py
   ```
5. Open `http://localhost:8000` in your browser, register a **Candidate** or **Evaluator** account, and begin an assessment.

### Cloud Deployment (Vercel)
1. Import this repository into **Vercel**.
2. Add `DATABASE_URL` (recommended: a managed cloud MySQL connection string), `JWT_SECRET`, `GEMINI_API_KEY`, and `GROQ_API_KEY` under **Project Settings → Environment Variables**.
3. Deploy — static assets are distributed via Vercel's Edge CDN, backend routes scale serverlessly, and the Evaluator dashboard automatically switches to periodic live polling when WebSockets are unavailable.
