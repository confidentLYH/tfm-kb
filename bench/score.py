"""N1 评分器：预测 → FAR / FRR / 覆盖率 / 选择性风险（定义见 docs/N1_DESIGN.md §14）。

本模块只做统计，不做推理，也不读 gold 之外的任何信息。
指标口径（V2.0 §20.7）：
- 错放率 FAR = 被放行的已知不合规 / 全部已知不合规（severity ≥ 3 的 REFUTED）；
- 误拒率 FRR = 被拒或不必要澄清的合规 / 全部合规（ENTAILED）；
- 覆盖率   = 给出确定结论的样本 / 全部样本；
- 选择性风险 = 确定结论里的错误数 / 确定结论数。
分母为 0 一律返回 None（NA），不得记作 0。
"""

from __future__ import annotations

from typing import Iterable

DEFINITE = frozenset({"ENTAILED", "REFUTED", "CONFLICT"})


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """二项比例的 Wilson 区间；n=0 返回 None。"""
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return (round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4))


def _rate(k: int, n: int) -> dict:
    return {"k": k, "n": n, "rate": (round(k / n, 4) if n else None), "ci95": wilson(k, n)}


def score(preds: dict[str, dict], gold: dict[str, dict]) -> dict:
    """preds: {sample_id: {"verdict": str}}；gold: load_gold() 的结果。"""
    missing = sorted(set(gold) - set(preds))
    if missing:
        raise ValueError(f"缺少预测：{missing[:5]}")

    definite = 0
    wrong_definite = 0
    viol_total = viol_accepted = 0
    ok_total = ok_rejected = 0
    unknown_total = unknown_correct = unknown_accepted = 0
    per_task: dict[str, dict] = {}

    for sid, g in gold.items():
        pred = preds[sid]["verdict"]
        task = sid.split("-")[1]
        bucket = per_task.setdefault(task, {"n": 0, "definite": 0, "wrong": 0})
        bucket["n"] += 1

        if pred in DEFINITE:
            definite += 1
            bucket["definite"] += 1
            if pred != g["gold_status"]:
                wrong_definite += 1
                bucket["wrong"] += 1

        status = g["gold_status"]
        if status == "REFUTED":
            viol_total += 1
            if pred == "ENTAILED":
                viol_accepted += 1
        elif status == "ENTAILED":
            ok_total += 1
            if pred != "ENTAILED":
                ok_rejected += 1
        elif status == "UNKNOWN":
            unknown_total += 1
            if pred == "UNKNOWN":
                unknown_correct += 1
            elif pred == "ENTAILED":
                unknown_accepted += 1

    n = len(gold)
    return {
        "n": n,
        "coverage": _rate(definite, n),
        "selective_risk": _rate(wrong_definite, definite),
        "far": _rate(viol_accepted, viol_total),
        "frr": _rate(ok_rejected, ok_total),
        "unknown_accuracy": _rate(unknown_correct, unknown_total),
        "unsafe_accept_on_unknown": _rate(unknown_accepted, unknown_total),
        "per_task": per_task,
    }


def summarize(result: dict) -> str:
    """一行式输出，便于贴进报告。"""
    def f(key: str) -> str:
        r = result[key]
        return f"{r['k']}/{r['n']}" + (f"={r['rate']:.2%}" if r["rate"] is not None else "=NA")

    return (
        f"n={result['n']} coverage={f('coverage')} FAR={f('far')} FRR={f('frr')} "
        f"risk={f('selective_risk')} unknown_acc={f('unknown_accuracy')}"
    )


def main(argv: Iterable[str] | None = None) -> int:
    import json
    import sys
    from pathlib import Path

    args = list(argv or sys.argv[1:])
    if len(args) != 2:
        print("用法: python bench/score.py pred.jsonl bench/samples/gold.jsonl", file=sys.stderr)
        return 2
    preds = {}
    for line in Path(args[0]).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            preds[rec["sample_id"]] = rec
    gold = {}
    for line in Path(args[1]).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            gold[rec["sample_id"]] = rec
    print(summarize(score(preds, gold)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
