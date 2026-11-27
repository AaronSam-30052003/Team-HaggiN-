# MavPulse · Hexaware Mavericks Rise & Shine

> **AI-Assisted Coding Assessment, Prompt-Telemetry & Integrity Evaluation Platform**

**MavPulse** evaluates engineering talent on *how effectively and responsibly they collaborate with AI*—not just whether their final code passes unit tests. Candidates solve a continuous multi-challenge sequence combining problem solving and real-world fault debugging inside a proctored browser workspace, while evaluators receive automated 100-point rubric scorecards, prompt-quality telemetry, token-efficiency analytics, and an interactive AI database analyst.

---

## Key Capabilities

### Candidate Assessment Studio
- **Progressive 3-Challenge Sequence:** Timed challenges scaling from **Basic (15m)** to **Intermediate (25m)** to **Advanced (35m)** across **Phase 1 (Build)** and **Phase 2 (Fault Debugging)**. Forward-only progression locks submitted, skipped, timed-out, or signed-out challenges.
- **Live Language Switching:** Switch between **Python**, **JavaScript (Node.js)**, **Java**, **C**, and **C++** mid-assessment via dropdown while preserving progress and running visible/hidden test cases.
- **Scoped AI Coding Assistant & Token Alerts:** Gemini and Groq assistant with guardrails, pre-send prompt compression lint, **50%** and **90%** usage pop-up notifications, and red critical budget telemetry at >=90%.

### Proctoring & Assessment Integrity
- **Zero-Media Browser Proctoring:** Built for restricted/VM workstations (no webcam or microphone required).
- **Clipboard & Context Lock:** Copy, cut, paste, and context menu actions are disabled throughout active challenges.
- **Activity Monitoring:** Tracks tab switches, focus loss, external pastes, skips, sign-outs, and timer expiry, automatically terminating assessments exceeding **15 proctoring flags**.

### Evaluator & Hiring Manager Dashboard
- **Quick Analysis Tab:** Highlights **Best Suited** candidates, collective **Coding vs. Prompting Time** by question, and individual multi-question time breakdowns.
- **Interactive Analytics (Apache ECharts):** Collective coding vs. prompting time chart, Score vs. Token Efficiency quadrant, Skill Radar vs. Cohort, Challenge Funnel, Proctoring Violations, and Cohort ROI Simulator.
- **Evaluator AI Analyst & Flight Recorder:** Query candidate attendance, time spent per question, prompts used, test pass rates, token consumption, and inspect step-by-step replay with formatted `.xlsx` workbook export.

---

## Technology Stack

- **Backend & API:** Python, FastAPI, Uvicorn, SQLAlchemy, PyJWT
- **Database:** **Supabase (PostgreSQL)** via `pg8000` (with Vercel `POSTGRES_URL` / `SUPABASE_DB_URL` support and local SQLite fallback when unset)
- **AI & Telemetry:** Google GenAI (`google-genai`), Groq SDK (`groq`), `tiktoken`
- **Frontend UI:** Responsive HTML5/CSS3 glassmorphism UI, Monaco Editor, Apache ECharts, WebSockets + serverless polling fallback
- **Reporting:** OpenPyXL (`.xlsx` export)

---

## Environment Configuration

Configure environment variables in `.env` (local) or **Vercel Project Settings → Environment Variables**:

| Variable | Description | Example |
|---|---|---|
| `SUPABASE_DB_URL` / `DATABASE_URL` / `POSTGRES_URL` | Supabase PostgreSQL connection string (Pooler or Direct URI) | `postgresql://postgres.[REF]:[PASSWORD]@aws-0-[REGION].pooler.supabase.com:6543/postgres` |
| `JWT_SECRET` | Secret key used to sign session tokens | Strong random string |
| `JWT_EXPIRE_MINUTES` | Session expiration duration | `720` |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | Google Gemini credentials & model | `gemini-2.5-flash` |
| `GROQ_API_KEY` / `GROQ_MODEL` | Groq credentials & model | `llama-3.3-70b-versatile` |
| `SANDBOX_TIMEOUT_SEC` | Execution timeout per test run (seconds) | `5` |
| `DEMO_FALLBACK` | Graceful offline AI fallback when API keys are omitted | `true` |

---

## Connecting Supabase & Running

### 1. Supabase Database Setup
1. Create a project in [Supabase](https://supabase.com) and copy your **PostgreSQL Connection String** from **Connect → Connection String** (Transaction Pooler recommended for Vercel).
2. Tables are created and seeded automatically on first API request — or you can pre-apply the schema from Supabase SQL Editor using the included `supabase/schema.sql`.

### 2. Local Development
1. Install dependencies: `pip install -r requirements.txt`
2. Add `SUPABASE_DB_URL` (or `DATABASE_URL`) and optional AI keys to `.env`.
3. Run `python run.py` and open `http://localhost:8000`.

### 3. Vercel Deployment
1. Push to GitHub and import into **Vercel** (or attach Supabase directly from **Vercel Storage**).
2. Ensure `SUPABASE_DB_URL`, `POSTGRES_URL`, or `DATABASE_URL` is set in **Environment Variables**, along with `JWT_SECRET`, `GEMINI_API_KEY`, and `GROQ_API_KEY`.
3. Deploy and verify `/api/health` returns `"database_ok": true` and `"database_source": "supabase"`.
