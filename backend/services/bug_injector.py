def inject_reproducible_bug(
    code: str,
    target: str,
    replacement: str,
    language: str = "python",
) -> tuple[str, bool, str]:
    if target and target in code:
        patched = code.replace(target, replacement, 1)
        return patched, True, "Exact pattern fault injected."

    mutations = [
        (" <= ", " < "),
        (" >= ", " > "),
        (" <=", " <"),
        (" >=", " >"),
        (" + 1", " + 0"),
        (" - 1", " - 0"),
        (" == 0", " == 1"),
        ("return True", "return False"),
        ("return true", "return false"),
    ]
    for old, new in mutations:
        if old in code:
            patched = code.replace(old, new, 1)
            return patched, True, f"Boundary fault injected (`{old.strip()}` -> `{new.strip()}`)."

    return code, False, "No injectable target found in current code."
