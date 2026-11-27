import json
import re
import time
from typing import Any

from backend.config import get_settings
from backend.services.token_engine import validate_prompt_strict


def extract_code_block(text: str, language: str = "python") -> str:
    pattern = rf"```(?:{language}|python|javascript|js|java|c\+\+|cpp|c|py)?\s*\n(.*?)```"
    match = re.search(pattern, text, flags=re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return ""


def strip_markdown_emphasis(text: str) -> str:
    # Preserve fenced code blocks while removing **, __, and ### artifacts from prose
    parts = re.split(r"(```[\s\S]*?```)", text)
    cleaned = []
    for part in parts:
        if part.startswith("```"):
            cleaned.append(part)
        else:
            p = part.replace("**", "").replace("__", "")
            p = re.sub(r"^#{1,6}\s*", "", p, flags=re.MULTILINE)
            cleaned.append(p)
    return "".join(cleaned).strip()


def _generic_snippet_for_prompt(lower: str, language: str) -> str | None:
    if any(k in lower for k in ["duplicate", "duplicates"]) and not any(k in lower for k in ["cooldown", "timestamp", "window", "service"]):
        if language == "javascript":
            return (
                "function findDuplicates(items) {\n"
                "  const seen = new Set();\n"
                "  const dups = new Set();\n"
                "  for (const x of items) {\n"
                "    if (seen.has(x)) dups.add(x);\n"
                "    seen.add(x);\n"
                "  }\n"
                "  return [...dups];\n"
                "}"
            )
        if language == "java":
            return (
                "import java.util.*;\n"
                "public class Solution {\n"
                "    public static List<Integer> findDuplicates(int[] items) {\n"
                "        Set<Integer> seen = new HashSet<>(), dups = new LinkedHashSet<>();\n"
                "        for (int x : items) if (!seen.add(x)) dups.add(x);\n"
                "        return new ArrayList<>(dups);\n"
                "    }\n"
                "}"
            )
        return (
            "def find_duplicates(items: list) -> list:\n"
            "    seen = set()\n"
            "    duplicates = []\n"
            "    for item in items:\n"
            "        if item in seen and item not in duplicates:\n"
            "            duplicates.append(item)\n"
            "        seen.add(item)\n"
            "    return duplicates"
        )
    return None


def _demo_generate_code(
    reference_solution: str,
    user_prompt: str,
    phase: str,
    bug_description: str,
    language: str,
) -> dict[str, Any]:
    lower = user_prompt.lower()

    if phase == "bug_injected":
        if not any(k in lower for k in ["fix", "bug", "boundary", "evict", "<=", ">=", "cycle", "len(order)", "fail", "debug", "edge", "cooldown"]):
            return {
                "text": "Summary: Clarification required.\nNotes: Describe the failing test behavior or boundary condition to fix.",
                "code": "",
                "model": "guardrail",
                "provider": "assistant",
                "latency_ms": 20,
                "strict_rejected": True,
            }
        reply = (
            f"Summary: Updated boundary and invariant logic for {language}.\n"
            f"Notes: Addressed {bug_description}\n\n"
            f"```{language}\n{reference_solution}\n```"
        )
        return {"text": reply, "code": reference_solution, "model": "standard", "provider": "assistant", "latency_ms": 180, "strict_rejected": False}

    generic = _generic_snippet_for_prompt(lower, language)
    if generic:
        reply = (
            f"Summary: Implemented {language} helper matching your request.\n"
            f"Notes: Time complexity O(n) using a hash set.\n\n"
            f"```{language}\n{generic}\n```"
        )
        return {"text": reply, "code": generic, "model": "standard", "provider": "assistant", "latency_ms": 140, "strict_rejected": False}

    domain_match = any(
        k in lower
        for k in [
            "allow_requests", "deduplicate_alerts", "resolve_build_order",
            "timestamps", "window", "limit", "rate", "throttle",
            "cooldown", "events", "suppress", "alert",
            "services", "deps", "prerequisite", "build order", "topological", "cycle", "dag",
            "deque", "heap", "evict", "boundary", "<=", ">=",
        ]
    )
    if not domain_match:
        return {
            "text": "Summary: Specification incomplete.\nNotes: Describe the exact function behavior, inputs/outputs, and rules.",
            "code": "",
            "model": "guardrail",
            "provider": "assistant",
            "latency_ms": 25,
            "strict_rejected": True,
        }

    if len(user_prompt.strip().split()) < 8 and not any(k in lower for k in ["edge", "empty", "o(n)", "deque", "heap"]):
        lines = reference_solution.splitlines()
        draft = "\n".join(lines[:-1] + ["    return []"]) if language == "python" and len(lines) > 3 else reference_solution
        reply = (
            f"Summary: Initial {language} draft generated.\n"
            f"Notes: Run tests and refine edge-case handling if needed.\n\n"
            f"```{language}\n{draft}\n```"
        )
        return {"text": reply, "code": draft, "model": "standard", "provider": "assistant", "latency_ms": 160, "strict_rejected": False}

    return {
        "text": (
            f"Summary: Generated structured {language} solution from your specification.\n"
            f"Notes: Covers primary flow and boundary conditions.\n\n"
            f"```{language}\n{reference_solution}\n```"
        ),
        "code": reference_solution,
        "model": "standard",
        "provider": "assistant",
        "latency_ms": 190,
        "strict_rejected": False,
    }


def generate_ai_code(
    provider: str,
    model: str | None,
    system_instruction: str,
    context_messages: list[dict[str, str]],
    language: str,
    challenge_meta: dict[str, Any],
) -> dict[str, Any]:
    is_valid, strict_msg = validate_prompt_strict(challenge_meta["raw_user_prompt"])
    if not is_valid:
        return {
            "text": f"Summary: Prompt blocked.\nNotes: {strict_msg}",
            "code": "",
            "provider": "assistant",
            "model": "guardrail",
            "latency_ms": 12,
            "strict_rejected": True,
        }

    settings = get_settings()
    prompt_text = context_messages[-1]["content"]
    t0 = time.perf_counter()

    if provider == "gemini" and settings.gemini_api_key:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=settings.gemini_api_key)
            chosen_model = model or settings.gemini_model
            resp = client.models.generate_content(
                model=chosen_model,
                contents=prompt_text,
                config=types.GenerateContentConfig(system_instruction=system_instruction, temperature=0.2),
            )
            text = strip_markdown_emphasis(resp.text or "")
            return {
                "text": text,
                "code": extract_code_block(text, language),
                "provider": "gemini",
                "model": chosen_model,
                "latency_ms": int((time.perf_counter() - t0) * 1000),
                "strict_rejected": False,
            }
        except Exception as exc:
            if not settings.demo_fallback:
                raise RuntimeError(f"Gemini error: {exc}") from exc

    if provider == "groq" and settings.groq_api_key:
        try:
            from groq import Groq

            client = Groq(api_key=settings.groq_api_key)
            chosen_model = model or settings.groq_model
            resp = client.chat.completions.create(
                model=chosen_model,
                messages=[{"role": "system", "content": system_instruction}, *context_messages],
                temperature=0.2,
            )
            text = strip_markdown_emphasis(resp.choices[0].message.content or "")
            return {
                "text": text,
                "code": extract_code_block(text, language),
                "provider": "groq",
                "model": chosen_model,
                "latency_ms": int((time.perf_counter() - t0) * 1000),
                "strict_rejected": False,
            }
        except Exception as exc:
            if not settings.demo_fallback:
                raise RuntimeError(f"Groq error: {exc}") from exc

    if settings.demo_fallback:
        ref_sol = (challenge_meta.get("reference_solutions") or {}).get(language) or challenge_meta["reference_solution"]
        return _demo_generate_code(
            reference_solution=ref_sol,
            user_prompt=challenge_meta["raw_user_prompt"],
            phase=challenge_meta["phase"],
            bug_description=challenge_meta["bug_description"],
            language=language,
        )

    raise RuntimeError("Selected AI provider key is not configured.")


def ai_compress_hint(prompt: str, base_lint: dict[str, Any]) -> dict[str, Any]:
    if not base_lint.get("is_valid_intent", True):
        return base_lint
    settings = get_settings()
    if not settings.groq_api_key or len(prompt.strip()) < 25:
        return base_lint

    try:
        from groq import Groq

        client = Groq(api_key=settings.groq_api_key)
        resp = client.chat.completions.create(
            model=settings.groq_fast_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Compress the user's coding prompt without losing technical constraints. "
                        "Reply strictly in JSON: {\"compressed_prompt\": str, \"tip\": str}."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            response_format={"type": "json_object"},
        )
        data = json.loads(resp.choices[0].message.content or "{}")
        if data.get("compressed_prompt"):
            base_lint["compressed_prompt"] = strip_markdown_emphasis(data["compressed_prompt"])
        if data.get("tip"):
            base_lint["hints"] = [strip_markdown_emphasis(data["tip"]), *base_lint["hints"][:2]]
    except Exception:
        pass
    return base_lint


def get_provider_status() -> dict[str, Any]:
    settings = get_settings()
    return {
        "gemini": {"configured": bool(settings.gemini_api_key), "default_model": settings.gemini_model},
        "groq": {"configured": bool(settings.groq_api_key), "default_model": settings.groq_model, "fast_model": settings.groq_fast_model},
        "demo_fallback": settings.demo_fallback,
    }
