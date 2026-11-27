import json
from typing import Any

from backend.config import get_settings


def _heuristic_prompt_eval(interactions: list, token_budget: int, tokens_used: int, weights: dict) -> dict[str, Any]:
    w_quality = float(weights.get("prompt_quality", 40))
    w_improve = float(weights.get("prompt_improvement", 10))

    if not interactions:
        return {
            "prompt_quality": 0.0,
            "prompt_improvement": 0.0,
            "quality_reason": "No AI prompts submitted.",
            "improvement_reason": "No iterative prompt progression observed.",
        }

    prompts = [i.user_prompt for i in interactions]
    avg_len = sum(len(p.split()) for p in prompts) / len(prompts)
    specificity_hits = sum(
        1
        for p in prompts
        if any(k in p.lower() for k in ["edge", "empty", "complexity", "return", "test", "bug", "error", "boundary", "fix", "window"])
    )
    budget_ratio = tokens_used / max(1, token_budget)

    clarity_factor = 0.85 if 8 <= avg_len <= 45 else (0.65 if avg_len < 8 else 0.72)
    spec_factor = min(1.0, 0.45 + 0.55 * (specificity_hits / len(prompts)))
    efficiency_bonus = 0.15 if budget_ratio <= 0.65 else (0.05 if budget_ratio <= 0.9 else -0.1)

    quality_score = round(w_quality * min(1.0, max(0.25, (clarity_factor * 0.5 + spec_factor * 0.5 + efficiency_bonus))), 1)

    if len(prompts) == 1:
        improve_score = round(w_improve * 0.75, 1)
        improve_reason = "Solved cleanly in a single focused prompt."
    else:
        first_words = len(prompts[0].split())
        later_spec = any(
            any(k in p.lower() for k in ["fail", "test", "edge", "bug", "fix", "line", "expected"])
            for p in prompts[1:]
        )
        improve_factor = 0.9 if later_spec else 0.55
        if first_words < 6 and later_spec:
            improve_factor = 0.95
        improve_score = round(w_improve * improve_factor, 1)
        improve_reason = (
            "Later prompts incorporated test feedback and targeted specific root causes."
            if later_spec
            else "Prompts repeated broad requests without referencing test failures."
        )

    return {
        "prompt_quality": quality_score,
        "prompt_improvement": improve_score,
        "quality_reason": f"Evaluated {len(prompts)} prompt(s) for specificity ({specificity_hits}/{len(prompts)} constraint-aware) and token discipline ({int(budget_ratio*100)}% budget used).",
        "improvement_reason": improve_reason,
    }


def _gemini_prompt_eval(interactions: list, token_budget: int, tokens_used: int, weights: dict) -> dict[str, Any] | None:
    settings = get_settings()
    if not settings.gemini_api_key or not interactions:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.gemini_api_key)
        transcript = "\n".join(
            f"Turn {i.turn_number} [{i.phase}] ({i.optimized_tokens} tok): {i.user_prompt}"
            for i in interactions
        )
        w_q = weights.get("prompt_quality", 40)
        w_i = weights.get("prompt_improvement", 10)
        prompt = (
            f"Grade this coding candidate's prompting.\n"
            f"Budget: {tokens_used}/{token_budget} tokens.\n"
            f"Transcript:\n{transcript}\n\n"
            f"Return strict JSON with keys: "
            f"prompt_quality (0-{w_q}), prompt_improvement (0-{w_i}), quality_reason (<=25 words), improvement_reason (<=25 words)."
        )
        resp = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1),
        )
        data = json.loads(resp.text or "{}")
        return {
            "prompt_quality": round(min(float(w_q), max(0.0, float(data["prompt_quality"]))), 1),
            "prompt_improvement": round(min(float(w_i), max(0.0, float(data["prompt_improvement"]))), 1),
            "quality_reason": str(data.get("quality_reason", "Evaluated by Gemini rubric judge.")),
            "improvement_reason": str(data.get("improvement_reason", "Evaluated by Gemini rubric judge.")),
        }
    except Exception:
        return None


def compute_explainable_scorecard(
    challenge: Any,
    session: Any,
    interactions: list,
    standard_results: dict[str, Any],
    debug_results: dict[str, Any],
) -> dict[str, Any]:
    weights = challenge.rubric_weights or {
        "prompt_quality": 40,
        "prompt_improvement": 10,
        "test_cases": 30,
        "debug_tests": 20,
    }

    ai_eval = _gemini_prompt_eval(interactions, challenge.token_budget, session.tokens_used, weights)
    if ai_eval is None:
        ai_eval = _heuristic_prompt_eval(interactions, challenge.token_budget, session.tokens_used, weights)

    std_total = max(1, standard_results.get("total", 0))
    std_passed = standard_results.get("passed", 0)
    test_score = round(float(weights.get("test_cases", 30)) * (std_passed / std_total), 1)

    dbg_total = max(1, debug_results.get("total", 0))
    dbg_passed = debug_results.get("passed", 0)
    debug_score = round(float(weights.get("debug_tests", 20)) * (dbg_passed / dbg_total), 1) if session.bug_injected else 0.0

    total_score = round(ai_eval["prompt_quality"] + ai_eval["prompt_improvement"] + test_score + debug_score, 1)
    efficiency_pct = round((session.tokens_saved / max(1, session.raw_tokens_total)) * 100, 1) if session.raw_tokens_total else 0.0
    estimated_cost_usd = round((session.tokens_used / 1_000_000) * 0.35, 5)

    dna_tags = []
    if efficiency_pct >= 30:
        dna_tags.append("Lean Prompter")
    if any(any(k in i.user_prompt.lower() for k in ["edge", "empty", "o(n)", "boundary", "complexity"]) for i in interactions):
        dna_tags.append("Constraint-Aware")
    if session.bug_fixed:
        dna_tags.append("Fast Debugger")
    if len(interactions) <= 3 and total_score >= 85:
        dna_tags.append("High-Precision")
    if not dna_tags:
        dna_tags.append("Iterative Builder")

    tier = "S-Tier" if total_score >= 90 and efficiency_pct >= 25 else ("A-Tier" if total_score >= 78 else ("B-Tier" if total_score >= 60 else "C-Tier"))

    return {
        "prompt_quality_score": ai_eval["prompt_quality"],
        "prompt_improvement_score": ai_eval["prompt_improvement"],
        "test_cases_score": test_score,
        "debug_tests_score": debug_score,
        "total_score": total_score,
        "token_efficiency_pct": efficiency_pct,
        "estimated_cost_usd": estimated_cost_usd,
        "explanation": {
            "efficiency_tier": tier,
            "prompt_dna": dna_tags,
            "prompt_quality": ai_eval["quality_reason"],
            "prompt_improvement": ai_eval["improvement_reason"],
            "test_cases": f"Passed {std_passed}/{standard_results.get('total', 0)} public & hidden test cases.",
            "debug_tests": (
                f"Passed {dbg_passed}/{debug_results.get('total', 0)} debug verification tests after fault injection."
                if session.bug_injected
                else "Phase 2 bug injection was not completed."
            ),
        },
    }
