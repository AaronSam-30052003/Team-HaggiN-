from sqlalchemy.orm import Session

from backend.models import CandidateSession, Challenge, TestCase, User


CHALLENGES_DATA = [
    {
        "slug": "log-anomaly-deduplicator",
        "title": "Challenge 1: Telemetry Alert Cooldown Engine",
        "difficulty": "Basic",
        "language": "python",
        "supported_languages": ["python", "javascript", "java", "c", "cpp"],
        "description": (
            "Implement `deduplicate_alerts(events, cooldown)` where `events` is a sorted list of `[timestamp, service]` pairs. "
            "Return emitted `[timestamp, service]` alerts, suppressing duplicates for the same service within `< cooldown` seconds. "
            "Suppressed alerts must NOT reset the cooldown timer."
        ),
        "function_name": "deduplicate_alerts",
        "bug_target": "ts - last_seen[svc] >= cooldown",
        "bug_replacement": "ts - last_seen[svc] > cooldown",
        "bug_description": "Boundary defect: alerts arriving at exact cooldown expiration (`ts - last_seen == cooldown`) are dropped.",
        "token_budget": 2200,
        "time_limit_sec": 900,
        "starter_templates": {
            "python": "def deduplicate_alerts(events: list[list], cooldown: int) -> list[list]:\n    pass\n",
            "javascript": "function deduplicate_alerts(events, cooldown) {\n  return [];\n}\n",
            "java": "import java.util.*;\npublic class Solution {\n    public static List<Object[]> deduplicate_alerts(Object[][] events, int cooldown) {\n        return new ArrayList<>();\n    }\n}\n",
            "c": "#include <stdio.h>\nint main(void) {\n    printf(\"[]\\n\");\n    return 0;\n}\n",
            "cpp": "#include <iostream>\nint main() {\n    std::cout << \"[]\\n\";\n    return 0;\n}\n",
        },
        "reference_solutions": {
            "python": (
                "def deduplicate_alerts(events: list[list], cooldown: int) -> list[list]:\n"
                "    if not events:\n"
                "        return []\n"
                "    last_seen = {}\n"
                "    emitted = []\n"
                "    for ts, svc in events:\n"
                "        if svc not in last_seen or ts - last_seen[svc] >= cooldown:\n"
                "            last_seen[svc] = ts\n"
                "            emitted.append([ts, svc])\n"
                "    return emitted\n"
            ),
            "javascript": (
                "function deduplicate_alerts(events, cooldown) {\n"
                "  const last = new Map();\n"
                "  const out = [];\n"
                "  for (const [ts, svc] of events) {\n"
                "    if (!last.has(svc) || ts - last.get(svc) >= cooldown) {\n"
                "      last.set(svc, ts);\n"
                "      out.push([ts, svc]);\n"
                "    }\n"
                "  }\n"
                "  return out;\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n"
                "public class Solution {\n"
                "    public static List<Object[]> deduplicate_alerts(Object[][] events, int cooldown) {\n"
                "        Map<String, Integer> last = new HashMap<>();\n"
                "        List<Object[]> out = new ArrayList<>();\n"
                "        for (Object[] ev : events) {\n"
                "            int ts = (Integer) ev[0];\n"
                "            String svc = (String) ev[1];\n"
                "            if (!last.containsKey(svc) || ts - last.get(svc) >= cooldown) {\n"
                "                last.put(svc, ts);\n"
                "                out.add(new Object[]{ts, svc});\n"
                "            }\n"
                "        }\n"
                "        return out;\n"
                "    }\n"
                "}\n"
            ),
        },
        "tests": [
            {"name": "Mixed services burst", "input_args": [[[1, "auth"], [2, "auth"], [3, "pay"], [7, "auth"]], 5], "expected_output": [[1, "auth"], [3, "pay"], [7, "auth"]], "is_hidden": False, "is_debug": False},
            {"name": "Empty events", "input_args": [[], 10], "expected_output": [], "is_hidden": False, "is_debug": False},
            {"name": "Single event", "input_args": [[[5, "cache"]], 10], "expected_output": [[5, "cache"]], "is_hidden": False, "is_debug": False},
            {"name": "Distinct services never block", "input_args": [[[1, "a"], [1, "b"], [1, "c"]], 100], "expected_output": [[1, "a"], [1, "b"], [1, "c"]], "is_hidden": False, "is_debug": False},
            {"name": "Suppressed events do not reset cooldown", "input_args": [[[0, "db"], [3, "db"], [4, "db"], [6, "db"]], 5], "expected_output": [[0, "db"], [6, "db"]], "is_hidden": False, "is_debug": False},
            {"name": "Multiple services interleaved", "input_args": [[[1, "s1"], [2, "s2"], [4, "s1"], [8, "s2"], [9, "s1"]], 5], "expected_output": [[1, "s1"], [2, "s2"], [8, "s2"], [9, "s1"]], "is_hidden": False, "is_debug": False},
            {"name": "Zero cooldown emits all", "input_args": [[[1, "db"], [1, "db"]], 0], "expected_output": [[1, "db"], [1, "db"]], "is_hidden": True, "is_debug": False},
            {"name": "Large timestamps", "input_args": [[[1000, "ml"], [1050, "ml"], [1100, "ml"]], 60], "expected_output": [[1000, "ml"], [1100, "ml"]], "is_hidden": True, "is_debug": False},
            {"name": "Exact cooldown expiration", "input_args": [[[0, "api"], [5, "api"], [10, "api"]], 5], "expected_output": [[0, "api"], [5, "api"], [10, "api"]], "is_hidden": False, "is_debug": True},
            {"name": "Alternating exact boundary", "input_args": [[[2, "edge"], [6, "edge"], [7, "edge"], [12, "edge"]], 5], "expected_output": [[2, "edge"], [7, "edge"], [12, "edge"]], "is_hidden": True, "is_debug": True},
        ],
    },
    {
        "slug": "sliding-window-rate-limiter",
        "title": "Challenge 2: Distributed API Rate Limiter",
        "difficulty": "Intermediate",
        "language": "python",
        "supported_languages": ["python", "javascript", "java", "c", "cpp"],
        "description": (
            "Implement `allow_requests(timestamps, window, limit)` for a sorted list of integer request timestamps, "
            "window duration `window` (>0), and max `limit` (>=1). Return booleans indicating whether each request is "
            "allowed such that at most `limit` allowed requests exist in `[t - window + 1, t]`. Rejected requests must not consume quota."
        ),
        "function_name": "allow_requests",
        "bug_target": "allowed[0] <= ts - window",
        "bug_replacement": "allowed[0] < ts - window",
        "bug_description": "Boundary defect: expired timestamps at exact edge `ts - window` are not evicted.",
        "token_budget": 3000,
        "time_limit_sec": 1500,
        "starter_templates": {
            "python": "def allow_requests(timestamps: list[int], window: int, limit: int) -> list[bool]:\n    pass\n",
            "javascript": "function allow_requests(timestamps, window, limit) {\n  return [];\n}\n",
            "java": "import java.util.*;\npublic class Solution {\n    public static boolean[] allow_requests(int[] timestamps, int window, int limit) {\n        return new boolean[0];\n    }\n}\n",
            "c": "#include <stdio.h>\nint main(void) {\n    printf(\"[]\\n\");\n    return 0;\n}\n",
            "cpp": "#include <iostream>\nint main() {\n    std::cout << \"[]\\n\";\n    return 0;\n}\n",
        },
        "reference_solutions": {
            "python": (
                "from collections import deque\n\n"
                "def allow_requests(timestamps: list[int], window: int, limit: int) -> list[bool]:\n"
                "    if not timestamps:\n"
                "        return []\n"
                "    allowed = deque()\n"
                "    result = []\n"
                "    for ts in timestamps:\n"
                "        while allowed and allowed[0] <= ts - window:\n"
                "            allowed.popleft()\n"
                "        if len(allowed) < limit:\n"
                "            allowed.append(ts)\n"
                "            result.append(True)\n"
                "        else:\n"
                "            result.append(False)\n"
                "    return result\n"
            ),
            "javascript": (
                "function allow_requests(timestamps, window, limit) {\n"
                "  const allowed = [];\n"
                "  let head = 0;\n"
                "  return timestamps.map((ts) => {\n"
                "    while (head < allowed.length && allowed[head] <= ts - window) head++;\n"
                "    if (allowed.length - head < limit) {\n"
                "      allowed.push(ts);\n"
                "      return true;\n"
                "    }\n"
                "    return false;\n"
                "  });\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n"
                "public class Solution {\n"
                "    public static boolean[] allow_requests(int[] timestamps, int window, int limit) {\n"
                "        boolean[] res = new boolean[timestamps.length];\n"
                "        Deque<Integer> q = new ArrayDeque<>();\n"
                "        for (int i = 0; i < timestamps.length; i++) {\n"
                "            int ts = timestamps[i];\n"
                "            while (!q.isEmpty() && q.peekFirst() <= ts - window) q.pollFirst();\n"
                "            if (q.size() < limit) {\n"
                "                q.addLast(ts);\n"
                "                res[i] = true;\n"
                "            }\n"
                "        }\n"
                "        return res;\n"
                "    }\n"
                "}\n"
            ),
        },
        "tests": [
            {"name": "Basic burst within window", "input_args": [[1, 2, 3, 4], 5, 2], "expected_output": [True, True, False, False], "is_hidden": False, "is_debug": False},
            {"name": "Rejected requests ignored", "input_args": [[1, 2, 2, 6, 7], 5, 2], "expected_output": [True, True, False, True, True], "is_hidden": False, "is_debug": False},
            {"name": "Empty timestamp list", "input_args": [[], 5, 2], "expected_output": [], "is_hidden": False, "is_debug": False},
            {"name": "All identical timestamps", "input_args": [[4, 4, 4, 4], 3, 2], "expected_output": [True, True, False, False], "is_hidden": False, "is_debug": False},
            {"name": "Window size 1", "input_args": [[1, 1, 2, 2, 3], 1, 1], "expected_output": [True, False, True, False, True], "is_hidden": False, "is_debug": False},
            {"name": "Large gaps between bursts", "input_args": [[1, 2, 100, 101, 102], 10, 2], "expected_output": [True, True, True, True, False], "is_hidden": False, "is_debug": False},
            {"name": "Single request limit 1", "input_args": [[10], 3, 1], "expected_output": [True], "is_hidden": True, "is_debug": False},
            {"name": "High limit allows all", "input_args": [[1, 2, 3, 4, 5], 10, 5], "expected_output": [True, True, True, True, True], "is_hidden": True, "is_debug": False},
            {"name": "Exact window boundary eviction", "input_args": [[1, 6, 11], 5, 1], "expected_output": [True, True, True], "is_hidden": False, "is_debug": True},
            {"name": "Dense boundary burst", "input_args": [[0, 1, 5, 5, 6], 5, 2], "expected_output": [True, True, True, False, True], "is_hidden": True, "is_debug": True},
        ],
    },
    {
        "slug": "dependency-build-order",
        "title": "Challenge 3: DAG Microservice Build Orchestrator",
        "difficulty": "Advanced",
        "language": "python",
        "supported_languages": ["python", "javascript", "java", "c", "cpp"],
        "description": (
            "Implement `resolve_build_order(services, deps)` where `deps` contains `[service, prerequisite]` pairs. "
            "Return the deterministic lexicographical build order using Kahn's algorithm with a min-heap, or `[]` if any cycle exists."
        ),
        "function_name": "resolve_build_order",
        "bug_target": "len(order) == len(services)",
        "bug_replacement": "len(order) >= 0",
        "bug_description": "Cycle detection defect: partial order returned instead of `[]` when cycles exist.",
        "token_budget": 3800,
        "time_limit_sec": 2100,
        "starter_templates": {
            "python": "def resolve_build_order(services: list[str], deps: list[list[str]]) -> list[str]:\n    pass\n",
            "javascript": "function resolve_build_order(services, deps) {\n  return [];\n}\n",
            "java": "import java.util.*;\npublic class Solution {\n    public static String[] resolve_build_order(String[] services, String[][] deps) {\n        return new String[0];\n    }\n}\n",
            "c": "#include <stdio.h>\nint main(void) {\n    printf(\"[]\\n\");\n    return 0;\n}\n",
            "cpp": "#include <iostream>\nint main() {\n    std::cout << \"[]\\n\";\n    return 0;\n}\n",
        },
        "reference_solutions": {
            "python": (
                "import heapq\n\n"
                "def resolve_build_order(services: list[str], deps: list[list[str]]) -> list[str]:\n"
                "    if not services:\n"
                "        return []\n"
                "    graph = {s: [] for s in services}\n"
                "    indeg = {s: 0 for s in services}\n"
                "    for svc, pre in deps:\n"
                "        graph[pre].append(svc)\n"
                "        indeg[svc] += 1\n"
                "    heap = [s for s, d in indeg.items() if d == 0]\n"
                "    heapq.heapify(heap)\n"
                "    order = []\n"
                "    while heap:\n"
                "        cur = heapq.heappop(heap)\n"
                "        order.append(cur)\n"
                "        for nxt in graph[cur]:\n"
                "            indeg[nxt] -= 1\n"
                "            if indeg[nxt] == 0:\n"
                "                heapq.heappush(heap, nxt)\n"
                "    return order if len(order) == len(services) else []\n"
            ),
            "javascript": (
                "function resolve_build_order(services, deps) {\n"
                "  if (!services.length) return [];\n"
                "  const graph = new Map(services.map((s) => [s, []]));\n"
                "  const indeg = new Map(services.map((s) => [s, 0]));\n"
                "  for (const [svc, pre] of deps) {\n"
                "    graph.get(pre).push(svc);\n"
                "    indeg.set(svc, indeg.get(svc) + 1);\n"
                "  }\n"
                "  const ready = services.filter((s) => indeg.get(s) === 0).sort();\n"
                "  const order = [];\n"
                "  while (ready.length) {\n"
                "    const cur = ready.shift();\n"
                "    order.push(cur);\n"
                "    for (const nxt of graph.get(cur)) {\n"
                "      indeg.set(nxt, indeg.get(nxt) - 1);\n"
                "      if (indeg.get(nxt) === 0) { ready.push(nxt); ready.sort(); }\n"
                "    }\n"
                "  }\n"
                "  return order.length === services.length ? order : [];\n"
                "}\n"
            ),
            "java": (
                "import java.util.*;\n"
                "public class Solution {\n"
                "    public static String[] resolve_build_order(String[] services, String[][] deps) {\n"
                "        if (services.length == 0) return new String[0];\n"
                "        Map<String, List<String>> g = new HashMap<>();\n"
                "        Map<String, Integer> ind = new HashMap<>();\n"
                "        for (String s : services) { g.put(s, new ArrayList<>()); ind.put(s, 0); }\n"
                "        for (String[] d : deps) { g.get(d[1]).add(d[0]); ind.put(d[0], ind.get(d[0]) + 1); }\n"
                "        PriorityQueue<String> pq = new PriorityQueue<>();\n"
                "        for (String s : services) if (ind.get(s) == 0) pq.add(s);\n"
                "        List<String> order = new ArrayList<>();\n"
                "        while (!pq.isEmpty()) {\n"
                "            String cur = pq.poll();\n"
                "            order.add(cur);\n"
                "            for (String nxt : g.get(cur)) {\n"
                "                ind.put(nxt, ind.get(nxt) - 1);\n"
                "                if (ind.get(nxt) == 0) pq.add(nxt);\n"
                "            }\n"
                "        }\n"
                "        return order.size() == services.length ? order.toArray(new String[0]) : new String[0];\n"
                "    }\n"
                "}\n"
            ),
        },
        "tests": [
            {"name": "Deterministic diamond DAG", "input_args": [["api", "auth", "db", "ui"], [["api", "db"], ["auth", "db"], ["ui", "api"], ["ui", "auth"]]], "expected_output": ["db", "api", "auth", "ui"], "is_hidden": False, "is_debug": False},
            {"name": "Disconnected services sorted", "input_args": [["c", "a", "b"], []], "expected_output": ["a", "b", "c"], "is_hidden": False, "is_debug": False},
            {"name": "Linear chain", "input_args": [["s3", "s2", "s1"], [["s2", "s1"], ["s3", "s2"]]], "expected_output": ["s1", "s2", "s3"], "is_hidden": False, "is_debug": False},
            {"name": "Single service", "input_args": [["gateway"], []], "expected_output": ["gateway"], "is_hidden": False, "is_debug": False},
            {"name": "Lexicographical tie-break", "input_args": [["z", "b", "a"], [["z", "a"]]], "expected_output": ["a", "b", "z"], "is_hidden": False, "is_debug": False},
            {"name": "Two independent chains", "input_args": [["d", "c", "b", "a"], [["b", "a"], ["d", "c"]]], "expected_output": ["a", "b", "c", "d"], "is_hidden": False, "is_debug": False},
            {"name": "Empty graph", "input_args": [[], []], "expected_output": [], "is_hidden": True, "is_debug": False},
            {"name": "Fan-in bottleneck", "input_args": [["deploy", "lint", "test", "build"], [["deploy", "lint"], ["deploy", "test"], ["deploy", "build"]]], "expected_output": ["build", "lint", "test", "deploy"], "is_hidden": True, "is_debug": False},
            {"name": "Cyclic dependency returns empty", "input_args": [["a", "b", "c"], [["a", "b"], ["b", "c"], ["c", "a"]]], "expected_output": [], "is_hidden": False, "is_debug": True},
            {"name": "Partial DAG with sub-cycle", "input_args": [["init", "x", "y"], [["x", "init"], ["x", "y"], ["y", "x"]]], "expected_output": [], "is_hidden": True, "is_debug": True},
        ],
    },
]


def seed_initial_data(db: Session) -> None:
    # Remove any legacy synthetic/demo candidate sessions and demo shortcut accounts
    db.query(CandidateSession).filter(CandidateSession.is_synthetic.is_(True)).delete(synchronize_session=False)
    db.query(User).filter(User.email.in_(["admin@hexaware.com", "maverick@hexaware.com"])).delete(synchronize_session=False)

    for item in CHALLENGES_DATA:
        existing = db.query(Challenge).filter(Challenge.slug == item["slug"]).first()
        if existing:
            existing.title = item["title"]
            existing.difficulty = item["difficulty"]
            existing.description = item["description"]
            existing.token_budget = item["token_budget"]
            existing.time_limit_sec = item["time_limit_sec"]
            existing.supported_languages = item["supported_languages"]
            existing.starter_templates = item["starter_templates"]
            existing.reference_solutions = item["reference_solutions"]
            if len(existing.test_cases) < 10:
                existing_names = {t.name for t in existing.test_cases}
                for tc in item["tests"]:
                    if tc["name"] not in existing_names:
                        db.add(TestCase(challenge_id=existing.id, **tc))
        else:
            tests = item["tests"]
            ch_dict = {k: v for k, v in item.items() if k != "tests"}
            ch_dict["starter_code"] = item["starter_templates"]["python"]
            ch_dict["reference_solution"] = item["reference_solutions"]["python"]
            ch = Challenge(**ch_dict)
            db.add(ch)
            db.flush()
            for t in tests:
                db.add(TestCase(challenge_id=ch.id, **t))

    db.commit()
