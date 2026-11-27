import difflib
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.auth import require_candidate
from backend.database import get_db
from backend.models import (
    CandidateSession,
    Challenge,
    CodeRevision,
    IntegrityLog,
    PromptInteraction,
    Scorecard,
    User,
)
from backend.realtime import live_manager
from backend.schemas import (
    AutosaveRequest,
    ChatPromptRequest,
    IntegrityEventRequest,
    LanguageSwitchRequest,
    PromptLintRequest,
    RunTestsRequest,
    SessionStartRequest,
    SubmitSessionRequest,
)
from backend.services.ai_router import ai_compress_hint, generate_ai_code
from backend.services.bug_injector import inject_reproducible_bug
from backend.services.sandbox import run_code_in_sandbox
from backend.services.scorer import compute_explainable_scorecard
from backend.services.token_engine import (
    build_optimized_context,
    count_tokens,
    lint_and_compress_prompt,
    update_rolling_summary,
)

router = APIRouter(prefix="/api/sessions", tags=["Candidate Sessions"])

MAX_INTEGRITY_FLAGS = 15
DIFFICULTY_ORDER = {"Basic": 1, "Intermediate": 2, "Advanced": 3}


def _apply_time_deltas(sess: CandidateSession, coding_delta: int = 0, prompting_delta: int = 0) -> None:
    if coding_delta > 0:
        sess.coding_seconds += min(120, int(coding_delta))
    if prompting_delta > 0:
        sess.prompting_seconds += min(120, int(prompting_delta))


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _get_owned_session(db: Session, session_id: int, user: User) -> CandidateSession:
    sess = db.get(CandidateSession, session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    if sess.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized to access this session")
    return sess


def _serialize_session(sess: CandidateSession) -> dict:
    ch = sess.challenge
    budget = ch.token_budget
    usage_pct = round((sess.tokens_used / max(1, budget)) * 100, 1)
    warning_level = "critical" if usage_pct >= 90 else ("half" if usage_pct >= 50 else "healthy")
    elapsed_sec = max(0, int((_utcnow() - sess.started_at).total_seconds()))
    remaining_sec = max(0, ch.time_limit_sec - elapsed_sec)
    return {
        "id": sess.id,
        "candidate_name": sess.candidate_name,
        "candidate_email": sess.candidate_email,
        "phase": sess.phase,
        "status": sess.status,
        "language": sess.language,
        "current_code": sess.current_code,
        "initial_tests_passed": sess.initial_tests_passed,
        "bug_injected": sess.bug_injected,
        "bug_fixed": sess.bug_fixed,
        "flag_count": sess.flag_count,
        "max_flags": MAX_INTEGRITY_FLAGS,
        "terminated_reason": sess.terminated_reason,
        "coding_seconds": sess.coding_seconds,
        "prompting_seconds": sess.prompting_seconds,
        "total_active_seconds": sess.coding_seconds + sess.prompting_seconds,
        "remaining_sec": remaining_sec,
        "started_at": sess.started_at.isoformat(),
        "submitted_at": sess.submitted_at.isoformat() if sess.submitted_at else None,
        "token_metrics": {
            "budget": budget,
            "used": sess.tokens_used,
            "remaining": max(0, budget - sess.tokens_used),
            "raw_total": sess.raw_tokens_total,
            "saved": sess.tokens_saved,
            "savings_pct": round((sess.tokens_saved / max(1, sess.raw_tokens_total)) * 100, 1) if sess.raw_tokens_total else 0.0,
            "usage_pct": usage_pct,
            "warning_level": warning_level,
        },
        "challenge": {
            "id": ch.id,
            "title": ch.title,
            "difficulty": ch.difficulty,
            "description": ch.description,
            "function_name": ch.function_name,
            "supported_languages": ch.supported_languages,
            "time_limit_sec": ch.time_limit_sec,
            "rubric_weights": ch.rubric_weights,
            "bug_description": ch.bug_description if sess.bug_injected else None,
        },
        "interactions": [
            {
                "id": i.id,
                "turn_number": i.turn_number,
                "phase": i.phase,
                "provider": i.provider,
                "model": i.model,
                "user_prompt": i.user_prompt,
                "ai_response": i.ai_response,
                "generated_code": i.generated_code,
                "raw_tokens": i.raw_tokens,
                "optimized_tokens": i.optimized_tokens,
                "tokens_saved": i.tokens_saved,
                "latency_ms": i.latency_ms,
                "efficiency_hint": i.efficiency_hint,
                "created_at": i.created_at.isoformat(),
            }
            for i in sorted(sess.interactions, key=lambda x: x.turn_number)
        ],
        "revisions": [
            {
                "id": r.id,
                "source": r.source,
                "code_snapshot": r.code_snapshot,
                "tests_passed": r.tests_passed,
                "tests_total": r.tests_total,
                "note": r.note,
                "created_at": r.created_at.isoformat(),
            }
            for r in sorted(sess.revisions, key=lambda x: x.id)
        ],
        "integrity_logs": [
            {"id": l.id, "event_type": l.event_type, "details": l.details, "created_at": l.created_at.isoformat()}
            for l in sorted(sess.integrity_logs, key=lambda x: x.id, reverse=True)[:25]
        ],
    }


def _compute_candidate_progress(db: Session, user: User) -> dict:
    challenges = sorted(
        db.query(Challenge).all(),
        key=lambda c: (DIFFICULTY_ORDER.get(c.difficulty, 9), c.id),
    )
    sessions = (
        db.query(CandidateSession)
        .filter(CandidateSession.user_id == user.id)
        .order_by(CandidateSession.id.desc())
        .all()
    )
    terminated = next((s for s in sessions if s.status == "terminated"), None)
    active = next((s for s in sessions if s.status == "active"), None)
    finished_ids = {s.challenge_id for s in sessions if s.status in ("submitted", "locked")}

    ordered_challenges = challenges[:3] if len(challenges) >= 3 else challenges
    next_challenge = next((c for c in ordered_challenges if c.id not in finished_ids), None)

    return {
        "challenges": ordered_challenges,
        "sessions": sessions,
        "terminated": terminated,
        "active": active,
        "finished_ids": finished_ids,
        "next_challenge": next_challenge,
    }


@router.get("/mine")
def list_my_sessions(user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    state = _compute_candidate_progress(db, user)
    ordered = state["challenges"]
    finished_ids = state["finished_ids"]
    next_ch = state["next_challenge"]
    terminated = state["terminated"]
    active = state["active"]

    steps = []
    for idx, ch in enumerate(ordered, start=1):
        sub_sess = next((s for s in state["sessions"] if s.challenge_id == ch.id and s.status == "submitted"), None)
        locked_sess = next((s for s in state["sessions"] if s.challenge_id == ch.id and s.status == "locked"), None)
        if sub_sess:
            step_status = "completed"
            lock_reason = ""
        elif locked_sess:
            step_status = "locked_signed_out"
            lock_reason = locked_sess.terminated_reason or "Locked"
        elif active and active.challenge_id == ch.id:
            step_status = "active"
            lock_reason = ""
        elif terminated:
            step_status = "closed_terminated"
            lock_reason = terminated.terminated_reason
        elif next_ch and next_ch.id == ch.id and not active:
            step_status = "unlocked"
            lock_reason = ""
        else:
            step_status = "locked"
            lock_reason = "Complete previous challenge first"

        steps.append({
            "step": idx,
            "challenge_id": ch.id,
            "title": ch.title,
            "difficulty": ch.difficulty,
            "description": ch.description,
            "token_budget": ch.token_budget,
            "time_limit_sec": ch.time_limit_sec,
            "total_tests": len(ch.test_cases),
            "step_status": step_status,
            "lock_reason": lock_reason,
            "active_session_id": active.id if active and active.challenge_id == ch.id else None,
            "score": sub_sess.scorecard.total_score if sub_sess and sub_sess.scorecard else (0.0 if locked_sess else None),
        })

    completed_count = len([s for s in steps if s["step_status"] in ("completed", "locked_signed_out")])
    return {
        "progress": {
            "completed_count": completed_count,
            "required_count": len(ordered),
            "all_completed": len(ordered) > 0 and all(c.id in finished_ids for c in ordered),
            "is_terminated": terminated is not None,
            "terminated_reason": terminated.terminated_reason if terminated else "",
            "active_session_id": active.id if active else None,
            "next_challenge_id": next_ch.id if next_ch else None,
        },
        "steps": steps,
        "sessions": [
            {
                "id": s.id,
                "challenge_id": s.challenge_id,
                "challenge_title": s.challenge.title,
                "language": s.language,
                "phase": s.phase,
                "status": s.status,
                "flag_count": s.flag_count,
                "terminated_reason": s.terminated_reason,
                "tokens_used": s.tokens_used,
                "total_score": s.scorecard.total_score if s.scorecard else None,
                "started_at": s.started_at.isoformat(),
            }
            for s in state["sessions"]
        ],
    }


@router.post("", status_code=201)
async def start_session(payload: SessionStartRequest, user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    state = _compute_candidate_progress(db, user)
    if state["terminated"]:
        raise HTTPException(status_code=403, detail="Assessment terminated due to proctoring violations (>15 flags).")
    if state["active"]:
        if state["active"].challenge_id == payload.challenge_id:
            return _serialize_session(state["active"])
        raise HTTPException(status_code=400, detail="Submit your active challenge before starting the next one.")

    next_ch = state["next_challenge"]
    if not next_ch:
        raise HTTPException(status_code=400, detail="All coding challenges have already been attempted.")
    if payload.challenge_id != next_ch.id:
        raise HTTPException(status_code=403, detail=f"Strict sequence enforced: '{next_ch.title}' is next.")

    lang = payload.language.lower()
    starter = (next_ch.starter_templates or {}).get(lang) or next_ch.starter_code

    sess = CandidateSession(
        user_id=user.id,
        candidate_name=user.full_name,
        candidate_email=user.email,
        challenge_id=next_ch.id,
        language=lang,
        current_code=starter,
        last_ai_code_snapshot=starter,
    )
    db.add(sess)
    db.flush()
    db.add(CodeRevision(session_id=sess.id, source="starter", code_snapshot=starter, note=f"Initialized ({lang})"))
    db.add(IntegrityLog(session_id=sess.id, event_type="proctor_verified", details=f"Assessment started · {next_ch.title} [{lang}]"))
    db.commit()
    db.refresh(sess)

    await live_manager.broadcast("session_started", {"candidate": user.full_name, "challenge": next_ch.title, "session_id": sess.id})
    return _serialize_session(sess)


@router.get("/{session_id}")
def get_session(session_id: int, user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    return _serialize_session(_get_owned_session(db, session_id, user))


@router.post("/{session_id}/signout-lock")
async def lock_session_on_signout(session_id: int, user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    sess = _get_owned_session(db, session_id, user)
    if sess.status != "active":
        return {"locked": False, "status": sess.status}

    sess.status = "locked"
    sess.phase = "locked"
    sess.submitted_at = _utcnow()
    sess.terminated_reason = "Signed out during active assessment"
    db.add(IntegrityLog(session_id=sess.id, event_type="signed_out", details="Challenge locked: candidate signed out"))

    existing = db.query(Scorecard).filter(Scorecard.session_id == sess.id).first()
    if not existing:
        db.add(
            Scorecard(
                session_id=sess.id,
                prompt_quality_score=0.0,
                prompt_improvement_score=0.0,
                test_cases_score=0.0,
                debug_tests_score=0.0,
                total_score=0.0,
                token_efficiency_pct=0.0,
                estimated_cost_usd=0.0,
                explanation={
                    "efficiency_tier": "Locked",
                    "prompt_dna": ["Signed Out"],
                    "prompt_quality": "Locked: candidate signed out before submission.",
                    "prompt_improvement": "Locked due to sign-out.",
                    "test_cases": "Not evaluated.",
                    "debug_tests": "Not evaluated.",
                },
            )
        )
    db.commit()
    await live_manager.broadcast("session_locked", {"candidate": sess.candidate_name, "session_id": sess.id, "reason": "Signed out"})
    return {"locked": True, "reason": sess.terminated_reason}


@router.post("/{session_id}/skip")
async def skip_and_lock_challenge(session_id: int, user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    sess = _get_owned_session(db, session_id, user)
    if sess.status != "active":
        raise HTTPException(status_code=403, detail=f"Session is {sess.status}")

    sess.status = "locked"
    sess.phase = "locked"
    sess.submitted_at = _utcnow()
    sess.terminated_reason = "Skipped by candidate (forward-only lock)"
    db.add(IntegrityLog(session_id=sess.id, event_type="skipped_locked", details="Candidate skipped challenge"))

    existing = db.query(Scorecard).filter(Scorecard.session_id == sess.id).first()
    if not existing:
        db.add(
            Scorecard(
                session_id=sess.id,
                prompt_quality_score=0.0,
                prompt_improvement_score=0.0,
                test_cases_score=0.0,
                debug_tests_score=0.0,
                total_score=0.0,
                token_efficiency_pct=0.0,
                estimated_cost_usd=0.0,
                explanation={
                    "efficiency_tier": "Skipped",
                    "prompt_dna": ["Skipped"],
                    "prompt_quality": "Challenge skipped by candidate.",
                    "prompt_improvement": "Not evaluated.",
                    "test_cases": "Not evaluated.",
                    "debug_tests": "Not evaluated.",
                },
            )
        )
    db.commit()
    prog = _compute_candidate_progress(db, user)
    next_ch = prog["next_challenge"]
    await live_manager.broadcast("session_locked", {"candidate": sess.candidate_name, "session_id": sess.id, "reason": "Skipped"})
    return {
        "skipped": True,
        "next_challenge_id": next_ch.id if next_ch else None,
        "all_completed": next_ch is None,
    }


@router.get("/{session_id}/diff")
def get_revision_diff(
    session_id: int,
    rev_id: int = Query(...),
    user: User = Depends(require_candidate),
    db: Session = Depends(get_db),
):
    sess = _get_owned_session(db, session_id, user)
    rev = next((r for r in sess.revisions if r.id == rev_id), None)
    if not rev:
        raise HTTPException(status_code=404, detail="Revision not found")
    diff_lines = list(
        difflib.unified_diff(
            rev.code_snapshot.splitlines(),
            sess.current_code.splitlines(),
            fromfile=f"Snapshot ({rev.source})",
            tofile="Current Editor",
            lineterm="",
        )
    )
    return {"revision_id": rev.id, "source": rev.source, "diff": diff_lines or ["No changes between selected snapshot and current code."]}


@router.post("/{session_id}/language")
async def switch_session_language(
    session_id: int,
    payload: LanguageSwitchRequest,
    user: User = Depends(require_candidate),
    db: Session = Depends(get_db),
):
    sess = _get_owned_session(db, session_id, user)
    if sess.status != "active":
        raise HTTPException(status_code=403, detail=f"Session is {sess.status}")

    ch = sess.challenge
    new_lang = payload.language.lower().strip()
    allowed = [l.lower() for l in (ch.supported_languages or ["python", "javascript", "java", "c", "cpp"])]
    if new_lang not in allowed:
        raise HTTPException(status_code=400, detail=f"Unsupported language: {new_lang}")

    prev_lang = sess.language
    if payload.code and prev_lang != new_lang:
        sess.current_code = payload.code
        db.add(CodeRevision(session_id=sess.id, source="lang_save", code_snapshot=payload.code, note=f"lang:{prev_lang}"))

    if prev_lang != new_lang:
        next_code = payload.target_code.strip()
        if not next_code:
            prev_rev = next(
                (r for r in reversed(sess.revisions) if f"lang:{new_lang}" in (r.note or "") or f"({new_lang})" in (r.note or "")),
                None,
            )
            next_code = prev_rev.code_snapshot if prev_rev else ((ch.starter_templates or {}).get(new_lang) or ch.starter_code)
        sess.language = new_lang
        sess.current_code = next_code
        sess.last_ai_code_snapshot = next_code
        db.add(CodeRevision(session_id=sess.id, source="lang_switch", code_snapshot=next_code, note=f"lang:{new_lang}"))
        db.add(IntegrityLog(session_id=sess.id, event_type="language_switched", details=f"Switched language {prev_lang} -> {new_lang}"))
        sess.last_saved_at = _utcnow()
        db.commit()
        db.refresh(sess)

    return _serialize_session(sess)


@router.post("/{session_id}/autosave")
def autosave_session(session_id: int, payload: AutosaveRequest, user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    sess = _get_owned_session(db, session_id, user)
    if sess.status != "active":
        return {"saved": False, "status": sess.status}
    sess.current_code = payload.code
    _apply_time_deltas(sess, payload.coding_seconds_delta, payload.prompting_seconds_delta)
    sess.last_saved_at = _utcnow()
    db.commit()
    return {
        "saved": True,
        "last_saved_at": sess.last_saved_at.isoformat(),
        "coding_seconds": sess.coding_seconds,
        "prompting_seconds": sess.prompting_seconds,
    }


@router.post("/{session_id}/lint")
def lint_prompt(session_id: int, payload: PromptLintRequest, user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    sess = _get_owned_session(db, session_id, user)
    base = lint_and_compress_prompt(payload.prompt, sess.challenge.token_budget, sess.tokens_used)
    return ai_compress_hint(payload.prompt, base)


@router.post("/{session_id}/chat")
async def prompt_ai(session_id: int, payload: ChatPromptRequest, user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    sess = _get_owned_session(db, session_id, user)
    if sess.status != "active":
        raise HTTPException(status_code=403, detail=f"Session is {sess.status}")

    ch = sess.challenge
    if payload.current_code:
        sess.current_code = payload.current_code

    interactions = sorted(sess.interactions, key=lambda x: x.turn_number)
    lint = lint_and_compress_prompt(payload.prompt, ch.token_budget, sess.tokens_used)
    ctx = build_optimized_context(
        challenge_title=ch.title,
        function_name=ch.function_name,
        language=sess.language,
        user_prompt=payload.prompt,
        current_code=sess.current_code,
        last_snapshot=sess.last_ai_code_snapshot,
        interactions=interactions,
        rolling_summary=sess.rolling_summary,
        use_optimization=payload.use_optimization,
    )

    try:
        ai_res = generate_ai_code(
            provider=payload.provider,
            model=payload.model,
            system_instruction=ctx["system_instruction"],
            context_messages=ctx["context_messages"],
            language=sess.language,
            challenge_meta={
                "title": ch.title,
                "reference_solution": ch.reference_solution,
                "reference_solutions": ch.reference_solutions,
                "starter_code": ch.starter_code,
                "raw_user_prompt": payload.prompt,
                "phase": sess.phase,
                "bug_description": ch.bug_description,
                "current_code": sess.current_code,
            },
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    output_tokens = count_tokens(ai_res["text"])
    if ai_res.get("strict_rejected"):
        raw_turn_tokens = count_tokens(payload.prompt) + output_tokens
        opt_turn_tokens = raw_turn_tokens
        saved_turn = 0
    else:
        raw_turn_tokens = ctx["raw_tokens"] + output_tokens
        opt_turn_tokens = ctx["optimized_tokens"] + output_tokens
        saved_turn = max(0, raw_turn_tokens - opt_turn_tokens)

    turn_num = len(interactions) + 1
    interaction = PromptInteraction(
        session_id=sess.id,
        turn_number=turn_num,
        phase=sess.phase,
        provider="assistant",
        model="optimized" if payload.use_optimization else "standard",
        user_prompt=payload.prompt,
        optimized_prompt=ctx["context_messages"][-1]["content"],
        ai_response=ai_res["text"],
        generated_code=ai_res["code"],
        raw_tokens=raw_turn_tokens,
        optimized_tokens=opt_turn_tokens,
        tokens_saved=saved_turn,
        latency_ms=ai_res["latency_ms"],
        efficiency_hint=lint["hints"][0] if lint["hints"] else "",
    )
    db.add(interaction)

    if ai_res["code"] and not ai_res.get("strict_rejected"):
        sess.current_code = ai_res["code"]
        sess.last_ai_code_snapshot = ai_res["code"]
        db.add(CodeRevision(session_id=sess.id, source="ai_generated", code_snapshot=ai_res["code"], note=f"Turn {turn_num}"))

    sess.tokens_used += opt_turn_tokens
    sess.raw_tokens_total += raw_turn_tokens
    sess.tokens_saved += saved_turn
    _apply_time_deltas(
        sess,
        payload.coding_seconds_delta,
        max(payload.prompting_seconds_delta, max(1, round(ai_res["latency_ms"] / 1000))),
    )
    sess.rolling_summary = update_rolling_summary(sess.rolling_summary, [*interactions, interaction])
    sess.last_saved_at = _utcnow()

    db.commit()
    db.refresh(sess)

    await live_manager.broadcast(
        "prompt_turn",
        {"candidate": sess.candidate_name, "session_id": sess.id, "turn": turn_num, "tokens_used": sess.tokens_used},
    )

    return {
        "session": _serialize_session(sess),
        "latest_interaction": {
            "turn_number": turn_num,
            "raw_tokens": raw_turn_tokens,
            "optimized_tokens": opt_turn_tokens,
            "tokens_saved": saved_turn,
            "strict_rejected": ai_res.get("strict_rejected", False),
            "lint_hints": lint["hints"],
        },
    }


@router.post("/{session_id}/run-tests")
def run_tests(session_id: int, payload: RunTestsRequest, user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    sess = _get_owned_session(db, session_id, user)
    if sess.status != "active":
        raise HTTPException(status_code=403, detail=f"Session is {sess.status}")
    ch = sess.challenge
    sess.current_code = payload.code
    _apply_time_deltas(sess, payload.coding_seconds_delta, payload.prompting_seconds_delta)
    sess.last_saved_at = _utcnow()

    include_debug = payload.include_debug or sess.bug_injected
    cases = [
        {"id": tc.id, "name": tc.name, "input_args": tc.input_args, "expected_output": tc.expected_output, "is_debug": tc.is_debug}
        for tc in ch.test_cases
        if (not tc.is_hidden) and (include_debug or not tc.is_debug)
    ]

    exec_out = run_code_in_sandbox(payload.code, sess.language, ch.function_name, cases)
    all_passed = exec_out["total"] > 0 and exec_out["passed"] == exec_out["total"]

    if not sess.bug_injected and all_passed:
        sess.initial_tests_passed = True
    if sess.bug_injected and all_passed:
        sess.bug_fixed = True

    db.add(CodeRevision(session_id=sess.id, source="test_run", code_snapshot=payload.code, tests_passed=exec_out["passed"], tests_total=exec_out["total"], note=f"Phase: {sess.phase}"))
    db.commit()
    return {
        **exec_out,
        "phase": sess.phase,
        "ready_for_bug_injection": (not sess.bug_injected) and all_passed,
        "bug_fixed": sess.bug_fixed,
    }


@router.post("/{session_id}/inject-bug")
async def trigger_bug_injection(session_id: int, user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    sess = _get_owned_session(db, session_id, user)
    if sess.status != "active":
        raise HTTPException(status_code=403, detail=f"Session is {sess.status}")
    if sess.bug_injected:
        return {"already_injected": True, "session": _serialize_session(sess)}

    ch = sess.challenge
    fallback_ref = (ch.reference_solutions or {}).get(sess.language) or ch.reference_solution
    patched, ok, msg = inject_reproducible_bug(sess.current_code or fallback_ref, ch.bug_target, ch.bug_replacement, sess.language)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)

    sess.current_code = patched
    sess.phase = "bug_injected"
    sess.bug_injected = True
    sess.bug_fixed = False
    sess.last_saved_at = _utcnow()

    db.add(CodeRevision(session_id=sess.id, source="bug_injection", code_snapshot=patched, note=msg))
    db.add(IntegrityLog(session_id=sess.id, event_type="bug_triggered", details=ch.bug_description))
    db.commit()
    db.refresh(sess)

    await live_manager.broadcast("bug_injected", {"candidate": sess.candidate_name, "session_id": sess.id, "challenge": ch.title})
    return {"injected": True, "message": msg, "bug_description": ch.bug_description, "session": _serialize_session(sess)}


@router.post("/{session_id}/integrity")
async def record_integrity_event(session_id: int, payload: IntegrityEventRequest, user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    sess = _get_owned_session(db, session_id, user)
    if sess.status != "active":
        return {"logged": False, "flag_count": sess.flag_count, "terminated": sess.status == "terminated"}

    sess.flag_count += 1
    db.add(IntegrityLog(session_id=sess.id, event_type=payload.event_type, details=f"[Flag #{sess.flag_count}] {payload.details[:240]}"))

    terminated = False
    if sess.flag_count > MAX_INTEGRITY_FLAGS:
        terminated = True
        sess.status = "terminated"
        sess.phase = "terminated"
        sess.submitted_at = _utcnow()
        sess.terminated_reason = f"Terminated: {sess.flag_count} proctoring flags exceeded limit ({MAX_INTEGRITY_FLAGS})."
        existing = db.query(Scorecard).filter(Scorecard.session_id == sess.id).first()
        if not existing:
            db.add(
                Scorecard(
                    session_id=sess.id,
                    prompt_quality_score=0.0,
                    prompt_improvement_score=0.0,
                    test_cases_score=0.0,
                    debug_tests_score=0.0,
                    total_score=0.0,
                    token_efficiency_pct=0.0,
                    estimated_cost_usd=0.0,
                    explanation={
                        "efficiency_tier": "Disqualified",
                        "prompt_dna": ["Terminated"],
                        "prompt_quality": "Session terminated due to proctoring violations.",
                        "prompt_improvement": "Disqualified (>15 integrity flags).",
                        "test_cases": "Not evaluated (terminated).",
                        "debug_tests": "Not evaluated (terminated).",
                    },
                )
            )
        await live_manager.broadcast("session_terminated", {"candidate": sess.candidate_name, "session_id": sess.id, "flags": sess.flag_count})
    else:
        await live_manager.broadcast("integrity_flag", {"candidate": sess.candidate_name, "session_id": sess.id, "event": payload.event_type, "flags": sess.flag_count})

    db.commit()
    return {
        "logged": True,
        "flag_count": sess.flag_count,
        "max_flags": MAX_INTEGRITY_FLAGS,
        "terminated": terminated,
        "terminated_reason": sess.terminated_reason,
    }


@router.post("/{session_id}/submit")
async def submit_session(session_id: int, payload: SubmitSessionRequest, user: User = Depends(require_candidate), db: Session = Depends(get_db)):
    sess = _get_owned_session(db, session_id, user)
    if sess.status != "active":
        raise HTTPException(status_code=403, detail=f"Cannot submit: session is {sess.status}")
    ch = sess.challenge
    sess.current_code = payload.code
    _apply_time_deltas(sess, payload.coding_seconds_delta, payload.prompting_seconds_delta)
    sess.status = "submitted"
    sess.phase = "submitted"
    sess.submitted_at = _utcnow()

    standard_cases = [{"id": tc.id, "name": tc.name, "input_args": tc.input_args, "expected_output": tc.expected_output, "is_debug": False} for tc in ch.test_cases if not tc.is_debug]
    debug_cases = [{"id": tc.id, "name": tc.name, "input_args": tc.input_args, "expected_output": tc.expected_output, "is_debug": True} for tc in ch.test_cases if tc.is_debug]

    std_res = run_code_in_sandbox(payload.code, sess.language, ch.function_name, standard_cases)
    dbg_res = run_code_in_sandbox(payload.code, sess.language, ch.function_name, debug_cases)

    if sess.bug_injected and dbg_res["total"] > 0 and dbg_res["passed"] == dbg_res["total"]:
        sess.bug_fixed = True

    interactions = sorted(sess.interactions, key=lambda x: x.turn_number)
    score_data = compute_explainable_scorecard(ch, sess, interactions, std_res, dbg_res)

    existing = db.query(Scorecard).filter(Scorecard.session_id == sess.id).first()
    if existing:
        for k, v in score_data.items():
            setattr(existing, k, v)
    else:
        db.add(Scorecard(session_id=sess.id, **score_data))

    db.add(
        CodeRevision(
            session_id=sess.id, source="final_submit", code_snapshot=payload.code,
            tests_passed=std_res["passed"] + dbg_res["passed"], tests_total=std_res["total"] + dbg_res["total"],
            note="Final submission",
        )
    )
    if payload.auto_timeout:
        db.add(IntegrityLog(session_id=sess.id, event_type="time_expired", details="Auto-submitted on timer expiry"))
    db.add(IntegrityLog(session_id=sess.id, event_type="submitted", details=f"Score: {score_data['total_score']}/100 · Flags: {sess.flag_count}"))
    db.commit()

    prog = _compute_candidate_progress(db, user)
    next_ch = prog["next_challenge"]

    await live_manager.broadcast(
        "session_submitted",
        {"candidate": sess.candidate_name, "session_id": sess.id, "total_score": score_data["total_score"], "tokens_used": sess.tokens_used},
    )

    return {
        "session_id": sess.id,
        "auto_timeout": payload.auto_timeout,
        "next_challenge_id": next_ch.id if next_ch else None,
        "all_completed": next_ch is None,
        "scorecard": score_data,
        "standard_tests": std_res,
        "debug_tests": dbg_res,
    }
