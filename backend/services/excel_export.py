import io
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill


def build_scorecards_workbook(rows: list[dict]) -> bytes:
    wb = Workbook()
    header_fill = PatternFill(start_color="040D43", end_color="040D43", fill_type="solid")
    accent_fill = PatternFill(start_color="3C2CDA", end_color="3C2CDA", fill_type="solid")
    zebra_fill = PatternFill(start_color="F4F6FB", end_color="F4F6FB", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)

    ws1 = wb.active
    ws1.title = "Mavericks Leaderboard"
    headers_1 = [
        "Candidate", "Persona / Track", "Challenge", "Status",
        "Prompt Quality (/40)", "Prompt Improv (/10)", "Test Cases (/30)", "Debug Tests (/20)",
        "Total Score (/100)", "Tokens Used", "Raw Tokens", "Tokens Saved", "Savings %", "Est. Cost ($)",
    ]
    ws1.append(headers_1)
    for col_idx in range(1, len(headers_1) + 1):
        cell = ws1.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for r_idx, row in enumerate(rows, start=2):
        values = [
            row["candidate_name"], row["persona_tag"], row["challenge_title"], row["status"],
            row["prompt_quality_score"], row["prompt_improvement_score"], row["test_cases_score"],
            row["debug_tests_score"], row["total_score"], row["tokens_used"], row["raw_tokens_total"],
            row["tokens_saved"], row["token_efficiency_pct"], row["estimated_cost_usd"],
        ]
        ws1.append(values)
        if r_idx % 2 == 0:
            for c_idx in range(1, len(values) + 1):
                ws1.cell(row=r_idx, column=c_idx).fill = zebra_fill

    ws2 = wb.create_sheet("Explainable Rubrics")
    headers_2 = ["Candidate", "Prompt Quality Rationale", "Prompt Improvement Rationale", "Test Rationale", "Debug Rationale"]
    ws2.append(headers_2)
    for col_idx in range(1, len(headers_2) + 1):
        cell = ws2.cell(row=1, column=col_idx)
        cell.fill = accent_fill
        cell.font = header_font

    for row in rows:
        exp = row.get("explanation") or {}
        ws2.append([
            row["candidate_name"], exp.get("prompt_quality", ""), exp.get("prompt_improvement", ""),
            exp.get("test_cases", ""), exp.get("debug_tests", ""),
        ])

    ws3 = wb.create_sheet("Token Audit Logs")
    headers_3 = ["Candidate", "Turn", "Phase", "Provider", "Model", "Raw Tokens", "Optimized Tokens", "Saved", "Efficiency Hint"]
    ws3.append(headers_3)
    for col_idx in range(1, len(headers_3) + 1):
        cell = ws3.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    for row in rows:
        for log in row.get("token_logs", []):
            ws3.append([
                row["candidate_name"], log["turn_number"], log["phase"], log["provider"], log["model"],
                log["raw_tokens"], log["optimized_tokens"], log["tokens_saved"], log["efficiency_hint"],
            ])

    for ws in (ws1, ws2, ws3):
        ws.freeze_panes = "A2"
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=12)
            ws.column_dimensions[col[0].column_letter].width = min(48, max(14, max_len + 3))

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
