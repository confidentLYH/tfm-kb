"""N4 评测：模板编译器在 B1（15 条）与留出集（10 条）上的真实表现。

两条曲线分开报，是为了让"模板能背下来"和"模板能泛化"分得开。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bench import heldout_compile, schema  # noqa: E402
from tfm.compile import compile_text, to_tsrl  # noqa: E402

HERE = Path(__file__).resolve().parent


def _norm_claim(claim) -> tuple:
    return tuple(round(float(x), 6) if isinstance(x, (int, float)) else x for x in claim)


def _same(a, b) -> bool:
    return {_norm_claim(c) for c in a} == {_norm_claim(c) for c in b}


def run_bench() -> list[dict]:
    inputs = schema.load_inputs(HERE / "samples" / "input.jsonl")
    gold = schema.load_gold(HERE / "samples" / "gold.jsonl")
    out = []
    for s in inputs:
        if s.task != "b1_compile":
            continue
        got = compile_text(s.input)
        g = gold[s.sample_id]
        ok_status = got.status == g["gold_status"]
        ok_claims = _same(got.claims, g["gold_claims"])
        ok_diag = set(got.diagnostics) == set(g["gold_diagnostics"])
        out.append({"sample_id": s.sample_id, "pattern": got.pattern,
                    "status": got.status, "gold": g["gold_status"],
                    "claims": [list(c) for c in got.claims],
                    "gold_claims": g["gold_claims"],
                    "ok": ok_status and ok_claims and ok_diag,
                    "ok_status": ok_status, "ok_claims": ok_claims, "ok_diag": ok_diag,
                    "note": got.note})
    return out


def run_heldout() -> list[dict]:
    out = []
    for i, (text, status, claims, note) in enumerate(heldout_compile.HELDOUT, start=1):
        got = compile_text(text)
        out.append({"id": f"H{i}", "text": text, "pattern": got.pattern,
                    "status": got.status, "gold": status,
                    "claims": [list(c) for c in got.claims],
                    "gold_claims": [list(c) for c in claims],
                    "ok": got.status == status and _same(got.claims, claims),
                    "note": note or got.note})
    return out


def main() -> int:
    b1 = run_bench()
    ho = run_heldout()
    lines = ["# N4 评测（模板编译器 v0.1）", ""]

    ok_b1 = sum(1 for r in b1 if r["ok"])
    lines.append(f"**B1（bench 内，15 条）**：完全正确 {ok_b1}/{len(b1)}"
                 f"（状态 {sum(r['ok_status'] for r in b1)}/{len(b1)}，"
                 f"claims {sum(r['ok_claims'] for r in b1)}/{len(b1)}，"
                 f"诊断 {sum(r['ok_diag'] for r in b1)}/{len(b1)}）")
    lines.append("")
    lines.append("| 样本 | 模板 | 状态 | 金标准 | claims | 一致 |")
    lines.append("|---|---|---|---|---|---|")
    for r in b1:
        lines.append(f"| {r['sample_id']} | {r['pattern']} | {r['status']} | {r['gold']} | "
                     f"{r['claims']} | {'✅' if r['ok'] else '❌'} |")

    ok_ho = sum(1 for r in ho if r["ok"])
    lines += ["", f"**留出集（bench 外，10 条新句子）**：正确 {ok_ho}/{len(ho)}", "",
              "| # | 文本 | 模板 | 状态 | 期望 | claims | 一致 |",
              "|---|---|---|---|---|---|---|"]
    for r in ho:
        lines.append(f"| {r['id']} | {r['text']} | {r['pattern']} | {r['status']} | "
                     f"{r['gold']} | {r['claims']} | {'✅' if r['ok'] else '❌'} |")

    text = "\n".join(lines)
    print(text)
    out_dir = Path(__file__).resolve().parents[1] / "outputs"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "n4_report.md").write_text(text + "\n", encoding="utf-8")
    (out_dir / "n4_detail.json").write_text(
        json.dumps({"b1": b1, "heldout": ho}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
