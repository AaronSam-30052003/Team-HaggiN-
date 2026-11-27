import json
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.models import CandidateSession, User
from backend.services.ai_router import strip_markdown_emphasis


def _build_db_snapshot(db: Session) -> dict:
    candidate_users = db.query(User).filter(User.role == "candidate").all()
    sessions = db.query(CandidateSession).order_by(CandidateSession.id.desc()).all()

    attended_ids = {s.user_id for s in sessions if s.user_id is not None}
    records = []
    for s in sessions:
        revs = sorted(s.revisions, key=lambda r: r.id)
        last_test = next((r for r in reversed(revs) if r.tests_total > 0), None)
        records.append({
            "session_id": s.id,
            "candidate_name": s.candidate_name,
            "candidate_email": s.candidate_email,
            "challenge": s.challenge.title,
            "difficulty": s.challenge.difficulty,
            "language": s.language,
            "status": s.status,
            "flag_count": s.flag_count,
            "terminated_reason": s.terminated_reason,
            "coding_seconds": int(s.coding_seconds or 0),
            "prompting_seconds": int(s.prompting_seconds or 0),
            "tokens_used": s.tokens_used,
            "raw_tokens": s.raw_tokens_total,
            "tokens_saved": s.tokens_saved,
            "tests_passed": last_test.tests_passed if last_test else 0,
            "tests_total": last_test.tests_total if last_test else len(s.challenge.test_cases),
            "total_score": s.scorecard.total_score if s.scorecard else None,
            "prompts": [
                {"turn": i.turn_number, "phase": i.phase, "prompt": i.user_prompt, "tokens": i.optimized_tokens}
                for i in sorted(s.interactions, key=lambda x: x.turn_number)
            ],
        })

    return {
        "registered_candidates": len(candidate_users),
        "attended_candidates": len(attended_ids) if attended_ids else len({s.candidate_email for s in sessions}),
        "total_sessions": len(sessions),
        "submitted_sessions": sum(1 for s in sessions if s.status == "submitted"),
        "locked_sessions": sum(1 for s in sessions if s.status == "locked"),
        "terminated_sessions": sum(1 for s in sessions if s.status == "terminated"),
        "total_tokens_used": sum(s.tokens_used for s in sessions),
        "total_tokens_saved": sum(s.tokens_saved for s in sessions),
        "sessions": records,
    }


def _structured_fallback(question: str, snap: dict) -> dict:
    q = question.lower()
    sessions = snap["sessions"]

    if not sessions:
        return {
            "headline": "Assessment Attendance Summary",
            "metrics": [
                {"label": "Registered Candidates", "value": str(snap["registered_candidates"])},
                {"label": "Attended Candidates", "value": "0"},
                {"label": "Total Sessions", "value": "0"},
            ],
            "items": [{"title": "No Sessions Recorded", "details": ["No candidate has started an assessment session yet."]}],
        }

    # Filter if question mentions a specific candidate name or email
    matched = [
        s for s in sessions
        if s["candidate_name"].lower() in q or s["candidate_email"].lower() in q
        or any(part in q for part in s["candidate_name"].lower().split() if len(part) >= 3)
    ]
    target = matched if matched else sessions

    metrics = [
        {"label": "Attended Candidates", "value": str(snap["attended_candidates"])},
        {"label": "Total Sessions", "value": str(snap["total_sessions"])},
        {"label": "Submitted", "value": str(snap["submitted_sessions"])},
        {"label": "Tokens Used", "value": f"{sum(s['tokens_used'] for s in target):,}"},
    ]

    items = []
    if any(k in q for k in ["time", "spent", "duration", "long", "slow", "writing"]):
        headline = "Time Spent Writing Code vs Prompts by Question"
        for s in sorted(target, key=lambda x: x["coding_seconds"] + x["prompting_seconds"], reverse=True)[:8]:
            items.append({
                "title": f"{s['candidate_name']} — {s['challenge']} ({s['difficulty']})",
                "details": [
                    f"Coding Time: {s['coding_seconds']}s | Prompting Time: {s['prompting_seconds']}s",
                    f"Prompts Sent: {len(s['prompts'])} | Score: {s['total_score'] if s['total_score'] is not None else 'Active'}/100",
                ],
            })
    elif any(k in q for k in ["suited", "best", "recommend", "fit"]):
        headline = "Candidate Suitability Summary"
        for s in sorted(target, key=lambda x: x["total_score"] or 0, reverse=True)[:8]:
            fit = (
                "Not Suited"
                if s["status"] == "terminated" or s["flag_count"] > 15
                else ("Best Suited" if (s["total_score"] or 0) >= 78 and s["flag_count"] <= 6 else "Review")
            )
            items.append({
                "title": f"{s['candidate_name']} — {fit}",
                "details": [
                    f"Challenge: {s['challenge']} | Score: {s['total_score'] if s['total_score'] is not None else 'Active'}/100",
                    f"Coding: {s['coding_seconds']}s | Prompting: {s['prompting_seconds']}s | Flags: {s['flag_count']}/15",
                ],
            })
    elif any(k in q for k in ["prompt", "asked", "question", "chat"]):
        headline = "Candidate Prompt Audit"
        for s in target[:6]:
            prompt_lines = [
                f"Turn {p['turn']} ({p['phase']}, {p['tokens']} tok): {p['prompt']}"
                for p in s["prompts"]
            ] or ["No prompts submitted in this session."]
            items.append({
                "title": f"{s['candidate_name']} — {s['challenge']}",
                "details": prompt_lines,
            })
    elif any(k in q for k in ["test", "pass", "score", "result"]):
        headline = "Test Case & Score Breakdown"
        for s in target[:8]:
            score_str = f"{s['total_score']}/100" if s["total_score"] is not None else "In Progress"
            items.append({
                "title": f"{s['candidate_name']} — {s['challenge']}",
                "details": [
                    f"Tests Passed: {s['tests_passed']} / {s['tests_total']}",
                    f"Score: {score_str} | Status: {s['status']} | Flags: {s['flag_count']}/15",
                ],
            })
    elif any(k in q for k in ["token", "budget", "cost", "saved", "efficiency"]):
        headline = "Token Consumption & Savings Report"
        for s in target[:8]:
            items.append({
                "title": f"{s['candidate_name']} — {s['challenge']}",
                "details": [
                    f"Tokens Used: {s['tokens_used']:,} | Raw Baseline: {s['raw_tokens']:,} | Saved: {s['tokens_saved']:,}",
                    f"Prompts Sent: {len(s['prompts'])} | Language: {s['language'].upper()}",
                ],
            })
    elif any(k in q for k in ["terminat", "lock", "flag", "sign", "proctor"]):
        headline = "Proctoring & Lock Audit"
        for s in target[:8]:
            items.append({
                "title": f"{s['candidate_name']} — {s['challenge']}",
                "details": [
                    f"Status: {s['status']} | Flags: {s['flag_count']}/15",
                    f"Note: {s['terminated_reason'] or 'No termination or sign-out lock.'}",
                ],
            })
    else:
        headline = "Live Database Candidate Overview"
        for s in target[:8]:
            score_str = f"{s['total_score']}/100" if s["total_score"] is not None else "Active"
            items.append({
                "title": f"{s['candidate_name']} ({s['language'].upper()}) — {s['challenge']}",
                "details": [
                    f"Status: {s['status']} | Score: {score_str} | Tests: {s['tests_passed']}/{s['tests_total']}",
                    f"Tokens Used: {s['tokens_used']:,} | Prompts: {len(s['prompts'])} | Flags: {s['flag_count']}/15",
                ],
            })

    return {"headline": headline, "metrics": metrics, "items": items}


def answer_evaluator_query(question: str, db: Session) -> dict:
    snap = _build_db_snapshot(db)
    settings = get_settings()

    if settings.gemini_api_key:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=settings.gemini_api_key)
            prompt = (
                "Answer the evaluator's question strictly using the provided JSON database snapshot. "
                "Do NOT use markdown symbols like **, *, or #. Return valid JSON with keys: "
                "headline (string), metrics (list of {label, value}), items (list of {title, details: list[str]}).\n\n"
                f"Question: {question}\n"
                f"Database Snapshot:\n{json.dumps(snap)[:12000]}"
            )
            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1),
            )
            data = json.loads(resp.text or "{}")
            if data.get("headline") and isinstance(data.get("items"), list):
                return {
                    "headline": strip_markdown_emphasis(str(data["headline"])),
                    "metrics": [
                        {"label": strip_markdown_emphasis(str(m["label"])), "value": strip_markdown_emphasis(str(m["value"]))}
                        for m in (data.get("metrics") or [])[:5]
                    ],
                    "items": [
                        {
                            "title": strip_markdown_emphasis(str(it["title"])),
                            "details": [strip_markdown_emphasis(str(d)) for d in (it.get("details") or [])],
                        }
                        for it in data["items"][:10]
                    ],
                }
        except Exception:
            pass

    return _structured_fallback(question, snap)
