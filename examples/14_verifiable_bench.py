"""N36 示例：跑一遍可验证推理最小评测集。

    $env:PYTHONPATH="src;."; python examples/14_verifiable_bench.py

重点看两件事：
1. 四项指标都写清了分母；
2. 只答「满足」的字面基线在四项上全部塌下来——否则指标不可信。
"""

from __future__ import annotations

from tfm.bench.verifiable import CASES, naive_baseline, run, to_markdown


def main() -> int:
    ours = run()
    base = naive_baseline()

    print(f"题数：{ours['metrics']['n_total']}（可判定 {ours['metrics']['n_answerable']}，"
          f"不可判定 {ours['metrics']['n_unanswerable']}）")
    print()
    print("== 逐题 ==")
    for r in ours["rows"]:
        exp = r["expect"] or "（不可判定）"
        mark = "OK " if r["ok"] else "BAD"
        print(f"  [{mark}] {r['id']:7s} 期望 {exp:13s} 实际 {r['verdict'] or '—':11s} {r['action']}")
    print()

    print("== 四指标（本系统 vs 只答「满足」的基线）==")
    keys = ("judge_accuracy", "refusal_accuracy", "hallucination_rate", "evidence_completeness")
    names = ("判定正确率", "拒判正确率", "幻觉率(↓)", "证据完整率")
    for k, n in zip(keys, names):
        print(f"  {n:12s} {ours['metrics'][k]!s:6s} vs {base['metrics'][k]!s}")
    print()

    print("== 题面与理由（节选）==")
    for c in CASES[:3]:
        print(f"  {c['id']}: {c['question']}  ← {c['why']}")
    print()
    print(f"Markdown 报告可写到 outputs/n37_verifiable.md（长度 {len(to_markdown(ours))} 字符）")
    return 0 if all(r["ok"] for r in ours["rows"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
