import difflib
import re
import tiktoken

_ENCODER = tiktoken.get_encoding("cl100k_base")

SYSTEM_INSTRUCTION = (
    "You are a coding assistant. You have NO access to any external assessment prompt or hidden problem statement. "
    "RULE 1: If the user sends a greeting, small talk, or asks you to 'generate code based on the challenge/case study' "
    "without describing any concrete algorithm or task, DO NOT generate code; ask them to specify the logic. "
    "RULE 2: Whenever the user describes a concrete coding task (even a helper or general algorithm like finding duplicates), "
    "implement ONLY what the user specified inside one fenced code block, plus a plain-text Summary and Notes. "
    "RULE 3: Never use markdown bold (**), italic (*), or heading (#) symbols in your explanation text."
)

FILLER_PATTERNS = [
    r"\bplease\b",
    r"\bkindly\b",
    r"\bcould you\b",
    r"\bcan you\b",
    r"\bi want you to\b",
    r"\bmake sure to\b",
    r"\bthank you\b",
    r"\bthanks\b",
]

GREETING_WORDS = {
    "hi", "hii", "hello", "hey", "hola", "yo", "sup", "good morning",
    "good afternoon", "good evening", "ok", "okay", "test", "testing",
    "help", "start", "code", "solve", "fix", "please", "thanks", "thank you",
}

SHORTCUT_PHRASES = [
    r"based on (the )?(case study|problem|challenge|question)",
    r"from (the )?(case study|problem|challenge|question)",
    r"read (the )?(case study|problem|challenge|question)",
    r"according to (the )?(case study|problem|challenge|question)",
    r"solve (the )?(problem|task|challenge|question)$",
    r"generate (the )?(full )?code( for this)?$",
    r"write (the )?(full )?code( for this)?$",
    r"give me (the )?(solution|answer|code)$",
]

TECHNICAL_KEYWORDS = {
    "implement", "function", "method", "class", "algorithm", "return", "array", "list",
    "deque", "queue", "stack", "heap", "map", "dict", "set", "loop", "edge", "empty",
    "boundary", "window", "limit", "cooldown", "graph", "cycle", "dag", "topological",
    "o(n)", "complexity", "bug", "error", "fail", "failing", "expected", "fix", "debug",
    "evict", "pop", "timestamp", "service", "sort", "handle", "check", "condition",
    "input", "output", "boolean", "integer", "string", "suppress", "prerequisite",
    "duplicate", "duplicates", "deduplicate", "unique", "rate", "throttle", "alert",
    "count", "frequency", "hash", "find", "filter", "remove", "merge", "search",
    "allow_requests", "deduplicate_alerts", "resolve_build_order",
}


def count_tokens(text: str) -> int:
    if not text:
        return 0
    return len(_ENCODER.encode(text))


def validate_prompt_strict(prompt: str) -> tuple[bool, str]:
    raw_lower = prompt.strip().lower()
    cleaned = re.sub(r"[^\w\s()\[\]<>=+-]", "", raw_lower).strip()
    if not cleaned:
        return False, "Empty prompt. Specify the function logic, inputs, outputs, or task you want implemented."

    words = cleaned.split()
    if cleaned in GREETING_WORDS or (len(words) <= 3 and all(w in GREETING_WORDS for w in words)):
        return (
            False,
            "No code generated for greeting/small-talk. Describe the algorithm, inputs, or logic you want to implement.",
        )

    for pat in SHORTCUT_PHRASES:
        if re.search(pat, raw_lower) and len(words) < 14:
            return (
                False,
                "AI cannot read the challenge automatically. Read the problem statement and specify the exact requirements in your prompt.",
            )

    has_tech = any(k in cleaned for k in TECHNICAL_KEYWORDS)
    if len(words) < 4 and not has_tech:
        return (
            False,
            "Insufficient specification. State the function behavior, data structures, edge cases, or bug details.",
        )

    return True, ""


def lint_and_compress_prompt(prompt: str, token_budget: int, tokens_used: int) -> dict:
    cleaned = prompt.strip()
    is_valid, strict_msg = validate_prompt_strict(cleaned)
    compressed = cleaned
    for pattern in FILLER_PATTERNS:
        compressed = re.sub(pattern, "", compressed, flags=re.IGNORECASE)
    compressed = re.sub(r"\s{2,}", " ", compressed).strip(" ,.")

    raw_est = count_tokens(cleaned)
    comp_est = count_tokens(compressed)
    hints = []

    if not is_valid:
        hints.append(strict_msg)
    else:
        if raw_est > 140:
            hints.append("Prompt is verbose. Use concise bullet constraints.")
        if "def " in cleaned or "function " in cleaned or "public " in cleaned or cleaned.count("\n") > 6:
            hints.append("Avoid pasting full code; the engine sends only your latest diff.")
        if not any(k in cleaned.lower() for k in ["edge", "empty", "complexity", "return", "error", "fix", "bug", "test", "boundary", "o("]):
            hints.append("Add edge-case constraints (empty input, boundary values, complexity).")
        if tokens_used >= int(token_budget * 0.75):
            hints.append("Budget >75%: send targeted single-fix prompts only.")

    clarity_score = 15 if not is_valid else min(100, max(40, 58 + (15 if comp_est >= 8 else -8) + (20 if not hints else 6)))
    if not hints:
        hints.append("Lean, well-scoped prompt.")

    return {
        "is_valid_intent": is_valid,
        "original_tokens": raw_est,
        "compressed_tokens": comp_est,
        "estimated_savings": max(0, raw_est - comp_est),
        "compressed_prompt": compressed if compressed else cleaned,
        "clarity_score": clarity_score,
        "hints": hints,
    }


def update_rolling_summary(previous_summary: str, interactions: list, latest_test_feedback: str = "") -> str:
    if len(interactions) <= 2:
        return previous_summary
    older = interactions[:-2]
    bullets = []
    for item in older[-3:]:
        snippet = item.user_prompt.replace("\n", " ")[:90]
        bullets.append(f"T{item.turn_number}({item.phase}): {snippet}")
    if latest_test_feedback:
        bullets.append(f"LastTests: {latest_test_feedback[:100]}")
    return " | ".join(bullets)


def build_optimized_context(
    challenge_title: str,
    function_name: str,
    language: str,
    user_prompt: str,
    current_code: str,
    last_snapshot: str,
    interactions: list,
    rolling_summary: str,
    use_optimization: bool = True,
) -> dict:
    raw_history = "\n".join(f"User: {i.user_prompt}\nAssistant: {i.ai_response}" for i in interactions)
    raw_payload = (
        f"System: {SYSTEM_INSTRUCTION}\n"
        f"Language: {language}\n"
        f"History:\n{raw_history}\n"
        f"Current Code:\n{current_code}\n"
        f"Request: {user_prompt}"
    )
    raw_tokens = count_tokens(raw_payload)

    if not use_optimization:
        return {
            "system_instruction": SYSTEM_INSTRUCTION,
            "context_messages": [{"role": "user", "content": raw_payload}],
            "raw_tokens": raw_tokens,
            "optimized_tokens": raw_tokens,
            "tokens_saved": 0,
            "techniques_applied": ["Unoptimized Baseline"],
        }

    recent_turns = interactions[-2:]
    window_text = "\n".join(
        f"T{i.turn_number}: {i.user_prompt[:140]} -> [code_len:{len(i.generated_code)}]"
        for i in recent_turns
    )

    if last_snapshot and current_code and last_snapshot != current_code:
        diff_lines = list(
            difflib.unified_diff(
                last_snapshot.splitlines(),
                current_code.splitlines(),
                fromfile="prev",
                tofile="curr",
                lineterm="",
                n=2,
            )
        )
        code_context = "Code Diff:\n" + "\n".join(diff_lines[:40]) if diff_lines else "Code unchanged."
    elif current_code and len(current_code) > 600:
        code_context = "Code Tail:\n" + current_code[-500:]
    else:
        code_context = f"Code:\n{current_code}" if current_code else "No code yet."

    summary_block = f"Summary: {rolling_summary}\n" if rolling_summary else ""
    optimized_user_msg = (
        f"Language: {language}\n"
        f"{summary_block}"
        f"Recent:\n{window_text or 'None'}\n"
        f"{code_context}\n"
        f"Request: {user_prompt}"
    )

    optimized_tokens = count_tokens(optimized_user_msg) + (count_tokens(SYSTEM_INSTRUCTION) if not interactions else 12)
    optimized_tokens = min(optimized_tokens, raw_tokens) if raw_tokens else optimized_tokens
    tokens_saved = max(0, raw_tokens - optimized_tokens)

    return {
        "system_instruction": SYSTEM_INSTRUCTION,
        "context_messages": [{"role": "user", "content": optimized_user_msg}],
        "raw_tokens": raw_tokens,
        "optimized_tokens": optimized_tokens,
        "tokens_saved": tokens_saved,
        "techniques_applied": [
            "Reusable System Prompt",
            "Sliding Window (Last 2 Turns) + Rolling Summary",
            "Unified Diff Code Context",
        ],
    }
