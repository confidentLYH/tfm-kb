"""N5 评测：B5（15 条）与数值留出集（7 条），外加"每个结果都必须复算通过"。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bench import heldout_numeric, schema  # noqa: E402
from tfm.numeric import solve, verify, verified  # noqa: E402

HERE = Path(__file__).resolve().parent
TOL = 1e-6


def _value_ok(a, b) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(float(a) - float(b)) <= TOL


def run_b5() -> list[dict]:
    inputs = schema.load_inputs(HERE / "samples" / "input.jsonl")
    gold = schema.load_gold(HERE / "samples" / "gold.jsonl")
    rows = []
    for s in inputs:
        if s.task != "b5_numeric":
            continue
        res = solve(s.input)
        checks = verify(res)
        g = gold[s.sample_id]
        rows.append({
            "sample_id": s.sample_id, "task": res.task, "status": res.status,
            "gold_status": g["gold_status"], "value": res.value,
            "gold_value": g["gold_value"], "diagnostics": list(res.diagnostics),
            "gold_diagnostics": g["gold_diagnostics"],
            "ok_status": res.status == g["gold_status"],
            "ok_value": _value_ok(res.value, g["gold_value"]),
            "ok_diag": set(res.diagnostics) == set(g["gold_diagnostics"]),
            "checks": [(c.name, c.ok, c.detail) for c in checks],
            "all_checks_ok": all(c.ok for c in checks),
        })
    return rows


def run_heldout() -> list[dict]:
    rows = []
    for i, (text, status, value, task, how) in enumerate(heldout_numeric.HELDOUT_NUMERIC, start=1):
        res = verified(solve(text))
        checks = verify(solve(text))
        rows.append({
            "id": f"NH{i}", "text": text, "task": res.task, "expect_task": task,
            "status": res.status, "gold_status": status, "value": res.value,
            "gold_value": value, "how": how,
            "ok": res.task == task and res.status == status and _value_ok(res.value, value),
            "all_checks_ok": all(c.ok for c in checks),
        })
    return rows


def main() -> int:
    b5, ho = run_b5(), run_heldout()
    ok_b5 = sum(1 for r in b5 if r["ok_status"] and r["ok_value"] and r["ok_diag"])
    chk_b5 = sum(1 for r in b5 if r["all_checks_ok"])
    ok_ho = sum(1 for r in ho if r["ok"] and r["all_checks_ok"])

    L = ["# N5 评测（数值/优化任务）", ""]
    L.append(f"**B5（bench 内，15 条）**：状态+数值+诊断全对 **{ok_b5}/{len(b5)}**；"
             f"独立复算通过 **{chk_b5}/{len(b5)}**")
    L.append("")
    L.append("| 样本 | 任务 | 状态 | 金标准 | 值 | 金值 | 诊断 | 复算 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for r in b5:
        L.append(f"| {r['sample_id']} | {r['task']} | {r['status']} | {r['gold_status']} | "
                 f"{r['value']} | {r['gold_value']} | {r['diagnostics'] or '[]'} | "
                 f"{'✅' if r['all_checks_ok'] else '❌'} |")

    L += ["", f"**留出集（手算答案，7 条）**：正确 **{ok_ho}/{len(ho)}**", "",
          "| # | 任务 | 状态 | 值 | 期望 | 手算依据 | 一致 | 复算 |",
          "|---|---|---|---|---|---|---|---|"]
    for r in ho:
        L.append(f"| {r['id']} | {r['task']} | {r['status']} | {r['value']} | "
                 f"{r['gold_value']} | {r['how']} | {'✅' if r['ok'] else '❌'} | "
                 f"{'✅' if r['all_checks_ok'] else '❌'} |")

    text = "\n".join(L)
    print(text)
    out = Path(__file__).resolve().parents[1] / "outputs"
    out.mkdir(exist_ok=True)
    (out / "n5_report.md").write_text(text + "\n", encoding="utf-8")
    (out / "n5_detail.json").write_text(
        json.dumps({"b5": b5, "heldout": ho}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
