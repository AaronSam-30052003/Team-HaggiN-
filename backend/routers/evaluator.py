import io
from collections import Counter, defaultdict
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.auth import decode_token, require_evaluator
from backend.database import get_db
from backend.models import CandidateSession, Challenge, IntegrityLog, Scorecard, User
from backend.schemas import EvaluatorQueryRequest
from backend.services.evaluator_assistant import answer_evaluator_query
from backend.services.excel_export import build_scorecards_workbook

router = APIRouter(prefix="/api/evaluator", tags=["Evaluator & Analytics"])
DIFFICULTY_ORDER = {"Basic": 1, "Intermediate": 2, "Advanced": 3}


def _compute_verdict(status: str, total_score: float, flag_count: int, efficiency_pct: float) -> str:
    if status == "terminated" or flag_count > 15:
        return "Disqualified"
    if status == "locked":
        return "Locked"
    if total_score >= 85 and flag_count <= 3 and efficiency_pct >= 20:
        return "Strong Hire"
    if total_score >= 70 and flag_count <= 8:
        return "Hire"
    return "Needs Review"


def _collect_scorecard_rows(db: Session) -> list[dict]:
    scorecards = db.query(Scorecard).order_by(Scorecard.total_score.desc()).all()
    rows = []
    for sc in scorecards:
        sess = sc.session
        ch = sess.challenge
        verdict = _compute_verdict(sess.status, sc.total_score, sess.flag_count, sc.token_efficiency_pct)
        revs = sorted(sess.revisions, key=lambda r: r.id)
        last_test = next((r for r in reversed(revs) if r.tests_total > 0), None)
        coding_sec = int(sess.coding_seconds or 0)
        prompting_sec = int(sess.prompting_seconds or 0)
        rows.append(
            {
                "session_id": sess.id,
                "candidate_name": sess.candidate_name,
                "candidate_email": sess.candidate_email,
                "is_synthetic": sess.is_synthetic,
                "persona_tag": sess.persona_tag,
                "challenge_id": ch.id,
                "challenge_title": ch.title,
                "difficulty": ch.difficulty,
                "language": sess.language,
                "status": sess.status,
                "verdict": verdict,
                "token_budget": ch.token_budget,
                "tokens_used": sess.tokens_used,
                "raw_tokens_total": sess.raw_tokens_total,
                "tokens_saved": sess.tokens_saved,
                "coding_seconds": coding_sec,
                "prompting_seconds": prompting_sec,
                "total_active_seconds": coding_sec + prompting_sec,
                "tests_passed": last_test.tests_passed if last_test else 0,
                "tests_total": last_test.tests_total if last_test else len(ch.test_cases),
                "prompt_quality_score": sc.prompt_quality_score,
                "prompt_improvement_score": sc.prompt_improvement_score,
                "test_cases_score": sc.test_cases_score,
                "debug_tests_score": sc.debug_tests_score,
                "total_score": sc.total_score,
                "token_efficiency_pct": sc.token_efficiency_pct,
                "estimated_cost_usd": sc.estimated_cost_usd,
                "explanation": sc.explanation,
                "prompt_turns": len(sess.interactions),
                "flag_count": sess.flag_count,
                "terminated_reason": sess.terminated_reason,
                "integrity_events": len(sess.integrity_logs),
                "token_logs": [
                    {
                        "turn_number": i.turn_number, "phase": i.phase, "provider": i.provider, "model": i.model,
                        "raw_tokens": i.raw_tokens, "optimized_tokens": i.optimized_tokens,
                        "tokens_saved": i.tokens_saved, "efficiency_hint": i.efficiency_hint,
                    }
                    for i in sorted(sess.interactions, key=lambda x: x.turn_number)
                ],
            }
        )
    return rows


def _build_question_time_stats(challenges: list[Challenge], rows: list[dict]) -> list[dict]:
    stats = []
    for ch in challenges[:3]:
        ch_rows = [r for r in rows if r["challenge_id"] == ch.id]
        n = len(ch_rows)
        tot_code = sum(r["coding_seconds"] for r in ch_rows)
        tot_prompt = sum(r["prompting_seconds"] for r in ch_rows)
        avg_code = round(tot_code / n, 1) if n else 0.0
        avg_prompt = round(tot_prompt / n, 1) if n else 0.0
        stats.append({
            "challenge_id": ch.id,
            "title": ch.title,
            "short_title": ch.title.split(":", 1)[-1].strip(),
            "difficulty": ch.difficulty,
            "attempts": n,
            "avg_coding_seconds": avg_code,
            "avg_prompting_seconds": avg_prompt,
            "avg_total_seconds": round(avg_code + avg_prompt, 1),
            "total_coding_seconds": tot_code,
            "total_prompting_seconds": tot_prompt,
            "is_highest_coding": False,
            "is_highest_prompting": False,
            "is_highest_total": False,
        })

    if stats and any(s["total_coding_seconds"] > 0 for s in stats):
        max(stats, key=lambda s: s["total_coding_seconds"])["is_highest_coding"] = True
    if stats and any(s["total_prompting_seconds"] > 0 for s in stats):
        max(stats, key=lambda s: s["total_prompting_seconds"])["is_highest_prompting"] = True
    if stats and any(s["total_coding_seconds"] + s["total_prompting_seconds"] > 0 for s in stats):
        max(stats, key=lambda s: s["total_coding_seconds"] + s["total_prompting_seconds"])["is_highest_total"] = True
    return stats


def _build_candidate_profiles(rows: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        key = r["candidate_email"] or r["candidate_name"]
        grouped[key].append(r)

    profiles = []
    for _key, items in grouped.items():
        ordered = sorted(items, key=lambda x: (DIFFICULTY_ORDER.get(x["difficulty"], 9), x["challenge_id"]))
        name = ordered[0]["candidate_name"]
        email = ordered[0]["candidate_email"]
        avg_score = round(sum(x["total_score"] for x in ordered) / len(ordered), 1)
        total_coding = sum(x["coding_seconds"] for x in ordered)
        total_prompting = sum(x["prompting_seconds"] for x in ordered)
        total_prompts = sum(x["prompt_turns"] for x in ordered)
        total_flags = sum(x["flag_count"] for x in ordered)
        any_disq = any(x["verdict"] == "Disqualified" for x in ordered)
        submitted_count = sum(1 for x in ordered if x["status"] == "submitted")

        most_coding = max(ordered, key=lambda x: x["coding_seconds"])
        most_prompting = max(ordered, key=lambda x: x["prompting_seconds"])
        most_active = max(ordered, key=lambda x: x["total_active_seconds"])

        if any_disq or total_flags > 15:
            best_suited_label = "Not Suited"
            is_best_suited = False
            reason = f"Disqualified or excessive proctoring flags ({total_flags})."
        elif avg_score >= 78 and submitted_count >= max(1, len(ordered) - 1) and total_flags <= 6:
            best_suited_label = "Best Suited"
            is_best_suited = True
            reason = f"High overall accuracy ({avg_score}/100), strong AI efficiency, and low flags ({total_flags})."
        elif avg_score >= 60 and submitted_count >= 1:
            best_suited_label = "Suitable"
            is_best_suited = False
            reason = f"Solid problem solving ({avg_score}/100 avg across {len(ordered)} challenge(s))."
        else:
            best_suited_label = "Needs Review"
            is_best_suited = False
            reason = f"Low completion or score ({avg_score}/100 avg)."

        profiles.append({
            "candidate_name": name,
            "candidate_email": email,
            "avg_score": avg_score,
            "challenges_attempted": len(ordered),
            "submitted_count": submitted_count,
            "total_coding_seconds": total_coding,
            "total_prompting_seconds": total_prompting,
            "total_active_seconds": total_coding + total_prompting,
            "total_prompts": total_prompts,
            "total_flags": total_flags,
            "most_coding_question": most_coding["challenge_title"],
            "most_coding_seconds": most_coding["coding_seconds"],
            "most_prompting_question": most_prompting["challenge_title"],
            "most_prompting_seconds": most_prompting["prompting_seconds"],
            "most_time_question": most_active["challenge_title"],
            "best_suited_label": best_suited_label,
            "is_best_suited": is_best_suited,
            "suitability_reason": reason,
            "questions": [
                {
                    "session_id": x["session_id"],
                    "challenge_title": x["challenge_title"],
                    "difficulty": x["difficulty"],
                    "language": x["language"],
                    "status": x["status"],
                    "verdict": x["verdict"],
                    "total_score": x["total_score"],
                    "coding_seconds": x["coding_seconds"],
                    "prompting_seconds": x["prompting_seconds"],
                    "prompt_turns": x["prompt_turns"],
                    "tests_passed": x["tests_passed"],
                    "tests_total": x["tests_total"],
                }
                for x in ordered
            ],
        })

    profiles.sort(key=lambda p: (p["is_best_suited"], p["avg_score"]), reverse=True)
    return profiles


@router.get("/scorecards")
def list_scorecards(_admin: User = Depends(require_evaluator), db: Session = Depends(get_db)):
    rows = _collect_scorecard_rows(db)
    total_used = sum(r["tokens_used"] for r in rows)
    total_raw = sum(r["raw_tokens_total"] for r in rows)
    total_saved = sum(r["tokens_saved"] for r in rows)
    avg_score = round(sum(r["total_score"] for r in rows) / max(1, len(rows)), 1)

    challenges = sorted(
        db.query(Challenge).all(),
        key=lambda c: (DIFFICULTY_ORDER.get(c.difficulty, 9), c.id),
    )
    challenge_funnel = []
    for ch in challenges[:3]:
        ch_rows = [r for r in rows if r["challenge_id"] == ch.id]
        submitted = sum(1 for r in ch_rows if r["status"] == "submitted")
        locked_or_term = sum(1 for r in ch_rows if r["status"] in ("locked", "terminated"))
        ch_avg = round(sum(r["total_score"] for r in ch_rows) / max(1, len(ch_rows)), 1) if ch_rows else 0.0
        challenge_funnel.append({
            "title": ch.title.split(":", 1)[-1].strip(),
            "submitted": submitted,
            "locked_terminated": locked_or_term,
            "avg_score": ch_avg,
        })

    question_time_stats = _build_question_time_stats(challenges, rows)
    candidate_profiles = _build_candidate_profiles(rows)

    flag_logs = db.query(IntegrityLog).filter(
        IntegrityLog.event_type.notin_(["proctor_verified", "session_started", "submitted", "bug_triggered", "language_switched"])
    ).all()
    violation_counts = dict(Counter(l.event_type for l in flag_logs))

    return {
        "summary": {
            "total_candidates": len(rows),
            "unique_candidates": len(candidate_profiles),
            "best_suited_count": sum(1 for p in candidate_profiles if p["is_best_suited"]),
            "avg_score": avg_score,
            "total_tokens_used": total_used,
            "total_raw_tokens": total_raw,
            "total_tokens_saved": total_saved,
            "overall_savings_pct": round((total_saved / max(1, total_raw)) * 100, 1) if total_raw else 0.0,
            "strong_hire_count": sum(1 for r in rows if r["verdict"] == "Strong Hire"),
            "disqualified_count": sum(1 for r in rows if r["verdict"] == "Disqualified"),
            "total_coding_seconds": sum(r["coding_seconds"] for r in rows),
            "total_prompting_seconds": sum(r["prompting_seconds"] for r in rows),
        },
        "challenge_funnel": challenge_funnel,
        "question_time_stats": question_time_stats,
        "candidate_profiles": candidate_profiles,
        "violation_counts": violation_counts,
        "candidates": rows,
    }


@router.get("/sessions/{session_id}/replay")
def get_session_replay(session_id: int, _admin: User = Depends(require_evaluator), db: Session = Depends(get_db)):
    sess = db.get(CandidateSession, session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    return {
        "session_id": sess.id,
        "candidate_name": sess.candidate_name,
        "persona_tag": sess.persona_tag,
        "challenge_title": sess.challenge.title,
        "coding_seconds": sess.coding_seconds,
        "prompting_seconds": sess.prompting_seconds,
        "interactions": [
            {
                "turn_number": i.turn_number, "phase": i.phase, "provider": i.provider, "model": i.model,
                "user_prompt": i.user_prompt, "ai_response": i.ai_response, "raw_tokens": i.raw_tokens,
                "optimized_tokens": i.optimized_tokens, "tokens_saved": i.tokens_saved, "efficiency_hint": i.efficiency_hint,
            }
            for i in sorted(sess.interactions, key=lambda x: x.turn_number)
        ],
        "revisions": [
            {"id": r.id, "source": r.source, "code_snapshot": r.code_snapshot, "tests_passed": r.tests_passed, "tests_total": r.tests_total, "note": r.note}
            for r in sorted(sess.revisions, key=lambda x: x.id)
        ],
        "integrity_logs": [
            {"event_type": l.event_type, "details": l.details, "created_at": l.created_at.isoformat()}
            for l in sorted(sess.integrity_logs, key=lambda x: x.id)
        ],
    }


@router.post("/assistant")
def query_evaluator_assistant(
    payload: EvaluatorQueryRequest,
    _admin: User = Depends(require_evaluator),
    db: Session = Depends(get_db),
):
    return answer_evaluator_query(payload.question.strip(), db)


@router.get("/export/excel")
def export_scorecards_excel(token: str = Query(...), db: Session = Depends(get_db)):
    payload = decode_token(token)
    if payload.get("role") not in ("admin", "evaluator"):
        raise HTTPException(status_code=403, detail="Evaluator or Admin role required")
    rows = _collect_scorecard_rows(db)
    content = build_scorecards_workbook(rows)
    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="mavpulse_scorecards.xlsx"'},
    )
