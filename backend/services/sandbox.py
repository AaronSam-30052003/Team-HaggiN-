import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any

from backend.config import get_settings


def get_runtime_status() -> dict[str, bool]:
    return {
        "python": True,
        "javascript": bool(shutil.which("node")),
        "java": bool(shutil.which("javac") and shutil.which("java")),
        "c": bool(shutil.which("gcc")),
        "cpp": bool(shutil.which("g++")),
    }


def _build_python_harness(code: str, function_name: str, cases: list[dict[str, Any]]) -> str:
    serialized = json.dumps(cases)
    return f"""import json, time
{code}

_cases = json.loads({serialized!r})
_results = []
for c in _cases:
    t0 = time.perf_counter()
    try:
        fn = globals().get({function_name!r})
        if fn is None:
            raise NameError("Function `{function_name}` not defined.")
        actual = fn(*c["input_args"])
        passed = actual == c["expected_output"]
        _results.append({{
            "id": c["id"], "name": c["name"], "is_debug": c["is_debug"],
            "passed": bool(passed), "expected": c["expected_output"], "actual": actual,
            "error": None if passed else f"Expected {{c['expected_output']!r}}, got {{actual!r}}",
            "runtime_ms": int((time.perf_counter() - t0) * 1000)
        }})
    except Exception as exc:
        _results.append({{
            "id": c["id"], "name": c["name"], "is_debug": c["is_debug"],
            "passed": False, "expected": c["expected_output"], "actual": None,
            "error": f"{{type(exc).__name__}}: {{exc}}",
            "runtime_ms": int((time.perf_counter() - t0) * 1000)
        }})
print("__MAVCODE_RESULT__" + json.dumps(_results))
"""


def _build_js_harness(code: str, function_name: str, cases: list[dict[str, Any]]) -> str:
    serialized = json.dumps(cases)
    return f"""{code}
const _cases = {serialized};
const _results = _cases.map((c) => {{
  const t0 = Date.now();
  try {{
    const fn = eval({function_name!r});
    if (typeof fn !== "function") throw new Error("Function `{function_name}` not defined.");
    const actual = fn(...c.input_args);
    const passed = JSON.stringify(actual) === JSON.stringify(c.expected_output);
    return {{
      id: c.id, name: c.name, is_debug: c.is_debug, passed,
      expected: c.expected_output, actual,
      error: passed ? null : `Expected ${{JSON.stringify(c.expected_output)}}, got ${{JSON.stringify(actual)}}`,
      runtime_ms: Date.now() - t0
    }};
  }} catch (err) {{
    return {{
      id: c.id, name: c.name, is_debug: c.is_debug, passed: false,
      expected: c.expected_output, actual: null, error: String(err), runtime_ms: Date.now() - t0
    }};
  }}
}});
console.log("__MAVCODE_RESULT__" + JSON.stringify(_results));
"""


def _to_java_literal(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, str):
        return json.dumps(val)
    if isinstance(val, list):
        if not val:
            return "new Object[0]"
        first = val[0]
        if isinstance(first, bool):
            return "new boolean[]{" + ", ".join("true" if x else "false" for x in val) + "}"
        if isinstance(first, int):
            return "new int[]{" + ", ".join(str(x) for x in val) + "}"
        if isinstance(first, str):
            return "new String[]{" + ", ".join(json.dumps(x) for x in val) + "}"
        if isinstance(first, list):
            if len(first) == 2 and isinstance(first[0], int) and isinstance(first[1], str):
                items = ", ".join(f"new Object[]{{{x[0]}, {json.dumps(x[1])}}}" for x in val)
                return f"new Object[][]{{{items}}}"
            if len(first) == 2 and isinstance(first[0], str) and isinstance(first[1], str):
                items = ", ".join(f"new String[]{{{json.dumps(x[0])}, {json.dumps(x[1])}}}" for x in val)
                return f"new String[][]{{{items}}}"
    return "null"


def _java_typed_empty(expected: Any) -> str:
    if isinstance(expected, list):
        if not expected:
            return "new Object[0]"
        if isinstance(expected[0], bool):
            return "new boolean[0]"
        if isinstance(expected[0], int):
            return "new int[0]"
        if isinstance(expected[0], str):
            return "new String[0]"
    return "new Object[0]"


def _run_java_sandbox(code: str, function_name: str, cases: list[dict[str, Any]], timeout: int) -> dict[str, Any]:
    if not (shutil.which("javac") and shutil.which("java")):
        return _runtime_missing_result("Java (javac/java)", cases)

    calls = []
    for idx, c in enumerate(cases):
        args_expr = []
        for arg in c["input_args"]:
            if isinstance(arg, list) and not arg:
                if function_name == "allow_requests":
                    args_expr.append("new int[0]")
                elif function_name == "deduplicate_alerts":
                    args_expr.append("new Object[0][0]")
                else:
                    args_expr.append("new String[0]" if idx == 0 or len(args_expr) == 0 else "new String[0][0]")
            else:
                args_expr.append(_to_java_literal(arg))
        exp_json = json.dumps(c["expected_output"], separators=(",", ":"))
        calls.append(
            f'try {{ long t0 = System.nanoTime(); Object res = Solution.{function_name}({", ".join(args_expr)}); '
            f'long ms = (System.nanoTime() - t0) / 1000000; String act = toJson(res); String exp = {json.dumps(exp_json)}; '
            f'System.out.println("CASE|" + {c["id"]} + "|" + (act.equals(exp) ? "1" : "0") + "|" + ms + "|" + act); }} '
            f'catch (Throwable e) {{ System.out.println("CASE|" + {c["id"]} + "|0|0|ERR:" + e.toString().replace("|"," ")); }}'
        )

    main_src = f"""import java.util.*;
public class Main {{
    static String toJson(Object obj) {{
        if (obj == null) return "null";
        if (obj instanceof boolean[]) {{
            boolean[] a = (boolean[]) obj;
            StringBuilder sb = new StringBuilder("[");
            for (int i = 0; i < a.length; i++) {{ if (i > 0) sb.append(","); sb.append(a[i]); }}
            return sb.append("]").toString();
        }}
        if (obj instanceof String[]) {{
            String[] a = (String[]) obj;
            StringBuilder sb = new StringBuilder("[");
            for (int i = 0; i < a.length; i++) {{ if (i > 0) sb.append(","); sb.append("\\"").append(a[i]).append("\\""); }}
            return sb.append("]").toString();
        }}
        if (obj instanceof Object[][]) {{
            Object[][] a = (Object[][]) obj;
            StringBuilder sb = new StringBuilder("[");
            for (int i = 0; i < a.length; i++) {{
                if (i > 0) sb.append(",");
                sb.append("[").append(a[i][0]).append(",\\"").append(a[i][1]).append("\\"]");
            }}
            return sb.append("]").toString();
        }}
        if (obj instanceof List<?>) {{
            List<?> list = (List<?>) obj;
            StringBuilder sb = new StringBuilder("[");
            for (int i = 0; i < list.size(); i++) {{
                if (i > 0) sb.append(",");
                Object item = list.get(i);
                sb.append(item instanceof String ? "\\"" + item + "\\"" : toJson(item));
            }}
            return sb.append("]").toString();
        }}
        return String.valueOf(obj);
    }}
    public static void main(String[] args) {{
        {chr(10).join(calls)}
    }}
}}
"""
    with tempfile.TemporaryDirectory(prefix="mavcode_java_") as tmpdir:
        with open(os.path.join(tmpdir, "Solution.java"), "w", encoding="utf-8") as f:
            f.write(code)
        with open(os.path.join(tmpdir, "Main.java"), "w", encoding="utf-8") as f:
            f.write(main_src)
        t0 = time.perf_counter()
        comp = subprocess.run(["javac", "Solution.java", "Main.java"], cwd=tmpdir, capture_output=True, text=True, timeout=timeout + 5)
        if comp.returncode != 0:
            return _compile_error_result(comp.stderr, cases, int((time.perf_counter() - t0) * 1000))
        run = subprocess.run(["java", "Main"], cwd=tmpdir, capture_output=True, text=True, timeout=timeout)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        by_id = {}
        for line in run.stdout.splitlines():
            if line.startswith("CASE|"):
                parts = line.split("|", 4)
                cid, ok, ms, act = int(parts[1]), parts[2] == "1", int(parts[3]), parts[4]
                by_id[cid] = (ok, ms, act)
        results = []
        for c in cases:
            ok, ms, act = by_id.get(c["id"], (False, 0, "No output"))
            results.append({
                "id": c["id"], "name": c["name"], "is_debug": c["is_debug"], "passed": ok,
                "expected": c["expected_output"], "actual": act,
                "error": None if ok else f"Expected {json.dumps(c['expected_output'])}, got {act}",
                "runtime_ms": ms,
            })
        return {"results": results, "passed": sum(1 for r in results if r["passed"]), "total": len(results), "stdout": run.stdout, "stderr": run.stderr, "elapsed_ms": elapsed_ms, "execution_mode": "java_sandbox"}


def _compile_error_result(stderr: str, cases: list[dict[str, Any]], elapsed_ms: int) -> dict[str, Any]:
    err = (stderr or "Compilation failed").strip()[:400]
    return {
        "results": [{"id": c["id"], "name": c["name"], "is_debug": c["is_debug"], "passed": False, "expected": c["expected_output"], "actual": None, "error": err, "runtime_ms": 0} for c in cases],
        "passed": 0, "total": len(cases), "stdout": "", "stderr": err, "elapsed_ms": elapsed_ms, "execution_mode": "compile_error",
    }


def _runtime_missing_result(runtime_name: str, cases: list[dict[str, Any]]) -> dict[str, Any]:
    msg = f"{runtime_name} compiler/runtime is not installed on PATH on this server."
    return {
        "results": [{"id": c["id"], "name": c["name"], "is_debug": c["is_debug"], "passed": False, "expected": c["expected_output"], "actual": None, "error": msg, "runtime_ms": 0} for c in cases],
        "passed": 0, "total": len(cases), "stdout": "", "stderr": msg, "elapsed_ms": 0, "execution_mode": "runtime_missing",
    }


def _run_c_cpp_sandbox(code: str, language: str, function_name: str, cases: list[dict[str, Any]], timeout: int) -> dict[str, Any]:
    compiler = "g++" if language == "cpp" else "gcc"
    if not shutil.which(compiler):
        return _runtime_missing_result(f"{language.upper()} ({compiler})", cases)
    # Standardize stdin/stdout execution for compiled C/C++ solutions containing main() or helper
    ext = ".cpp" if language == "cpp" else ".c"
    with tempfile.TemporaryDirectory(prefix="mavcode_cc_") as tmpdir:
        src = os.path.join(tmpdir, f"solution{ext}")
        exe = os.path.join(tmpdir, "solution.exe")
        with open(src, "w", encoding="utf-8") as f:
            f.write(code)
        t0 = time.perf_counter()
        comp = subprocess.run([compiler, src, "-O2", "-o", exe], cwd=tmpdir, capture_output=True, text=True, timeout=timeout + 5)
        if comp.returncode != 0:
            return _compile_error_result(comp.stderr, cases, int((time.perf_counter() - t0) * 1000))
        results = []
        for c in cases:
            payload = json.dumps(c["input_args"]) + "\n"
            t_case = time.perf_counter()
            run = subprocess.run([exe], input=payload, cwd=tmpdir, capture_output=True, text=True, timeout=timeout)
            ms = int((time.perf_counter() - t_case) * 1000)
            out = run.stdout.strip()
            exp = json.dumps(c["expected_output"], separators=(",", ":"))
            ok = out.replace(" ", "") == exp
            results.append({
                "id": c["id"], "name": c["name"], "is_debug": c["is_debug"], "passed": ok,
                "expected": c["expected_output"], "actual": out,
                "error": None if ok else f"Expected {exp}, got {out or run.stderr.strip()}", "runtime_ms": ms,
            })
        return {"results": results, "passed": sum(1 for r in results if r["passed"]), "total": len(results), "stdout": "", "stderr": "", "elapsed_ms": int((time.perf_counter() - t0) * 1000), "execution_mode": f"{language}_sandbox"}


def run_code_in_sandbox(
    code: str,
    language: str,
    function_name: str,
    test_cases: list[dict[str, Any]],
) -> dict[str, Any]:
    settings = get_settings()
    if not test_cases:
        return {"results": [], "passed": 0, "total": 0, "stderr": "", "execution_mode": "none"}

    lang = language.lower()
    if lang == "java":
        return _run_java_sandbox(code, function_name, test_cases, settings.sandbox_timeout_sec)
    if lang in ("c", "cpp"):
        return _run_c_cpp_sandbox(code, lang, function_name, test_cases, settings.sandbox_timeout_sec)

    if lang == "javascript":
        if not shutil.which("node"):
            return _runtime_missing_result("Node.js", test_cases)
        harness = _build_js_harness(code, function_name, test_cases)
        suffix = ".js"
        cmd_prefix = ["node"]
    else:
        harness = _build_python_harness(code, function_name, test_cases)
        suffix = ".py"
        cmd_prefix = [sys.executable, "-I"]

    with tempfile.TemporaryDirectory(prefix="mavcode_exec_") as tmpdir:
        script_path = os.path.join(tmpdir, f"runner{suffix}")
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(harness)

        safe_env = {k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH", "PYTHONHOME", "TMPDIR", "TEMP", "TMP") if k in os.environ}
        safe_env["PYTHONIOENCODING"] = "utf-8"

        t0 = time.perf_counter()
        try:
            proc = subprocess.run(
                [*cmd_prefix, script_path],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=settings.sandbox_timeout_sec,
                env=safe_env,
            )
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
            marker = "__MAVCODE_RESULT__"
            if marker in stdout:
                payload = stdout.split(marker, 1)[1].strip().splitlines()[0]
                results = json.loads(payload)
                passed = sum(1 for r in results if r["passed"])
                return {
                    "results": results, "passed": passed, "total": len(results),
                    "stdout": stdout.split(marker, 1)[0].strip(), "stderr": stderr.strip(),
                    "elapsed_ms": elapsed_ms, "execution_mode": f"{lang}_sandbox",
                }
            return _compile_error_result(stderr or "Syntax or runtime error before test execution.", test_cases, elapsed_ms)
        except subprocess.TimeoutExpired:
            return {
                "results": [
                    {
                        "id": c["id"], "name": c["name"], "is_debug": c["is_debug"], "passed": False,
                        "expected": c["expected_output"], "actual": None,
                        "error": f"Execution timed out after {settings.sandbox_timeout_sec}s.",
                        "runtime_ms": settings.sandbox_timeout_sec * 1000,
                    }
                    for c in test_cases
                ],
                "passed": 0, "total": len(test_cases), "stdout": "", "stderr": "TimeoutExpired",
                "elapsed_ms": settings.sandbox_timeout_sec * 1000, "execution_mode": f"{lang}_timeout",
            }
