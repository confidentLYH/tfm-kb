"""N38 示例：拒判之后把缺的那一格问回来。

    $env:PYTHONPATH="src;."; python examples/15_dialog.py

看三件事：
1. 澄清是"BC 区段的容量上限（同时可容纳几列车）"，不是"参数缺失"；
2. 补一句之后结论真的变了（不是又把问题抛回来）；
3. 需要改事实库的槽位，系统直接说做不到，不假装能补。
"""

from __future__ import annotations

from tfm.bench.verifiable import TWO, _facts
from tfm.llm.dialog import ClarifySession


def run_case(title: str, question: str, answer: str, facts=TWO) -> int:
    print(f"== {title} ==")
    print(f"用户：{question}")
    s = ClarifySession(question, store=_facts(facts))
    first = s.ask()
    print(f"系统（第 1 轮，{first['action']}）：")
    for line in first["answer"].splitlines():
        print(f"    {line}")
    if first["action"] != "clarify":
        print()
        return 0
    print(f"用户：{answer}")
    try:
        out = s.supply(answer)
    except ValueError as exc:
        print(f"系统：{exc}")
        print()
        return 0
    print(f"系统（第 2 轮，{out['action']} / {out['verdict']}）：")
    for line in out["answer"].splitlines()[:4]:
        print(f"    {line}")
    print(f"    （注入的陈述：{out['turns'][-1]['injected']}）")
    print()
    return 0


def main() -> int:
    run_case("容量缺值", "BC 区段容量上限若干，是否超容量？", "1")
    run_case("时刻口径缺容量", "BC 区段在 15 时容量上限若干，是否超容量？", "1")
    run_case("缺限速", "T1 速度记为 132 km/h，是否超速？", "120")
    run_case("缺区段清单", "申报 A—B 区段是否存在？", "A—B、B—C")
    run_case("需要改库的那一类（只有一条窗）", "BC 区段容量为 1，是否超容量？",
             "T2 从 20 到 25", facts=("Occupancy(T1, Section_BC, 10, 20)",))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
