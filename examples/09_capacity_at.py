"""N31 示例：同一句容量问句，问"峰值"还是问"这会儿"。

    $env:PYTHONPATH="src;."; python examples/09_capacity_at.py

知识库：T1 占 [10,20)、T2 占 [12,16)、T3 占 [18,26)，区段容量 1。

- "15 时容量够吗" → 此刻 T1+T2 两列压在一条线上 → 超容量；
- "11 时容量够吗" → 此刻只有 T1 → 够；
- "容量够吗"（不问时刻）→ 历史峰值 2 → 超容量（这条线确实堵过）；
- "30 时容量够吗" → 此刻无人 → 够，并注明"以占用窗记录完整为前提"。

峰值与时刻是两个问题：峰值永远 ≥ 时刻值，谁也不能替代谁。
"""

from __future__ import annotations

from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

BASE = ["Occupancy(T1, Section_BC, 10, 20)",
        "Occupancy(T2, Section_BC, 12, 16)",
        "Occupancy(T3, Section_BC, 18, 26)"]


def store() -> FactStore:
    s = FactStore()
    for t in BASE:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def main() -> int:
    s = store()
    qs = ("BC 区段在 11 时容量为 1，是否超容量？",
          "BC 区段在 15 时容量为 1，是否超容量？",
          "BC 区段在 30 时容量为 1，是否超容量？",
          "BC 区段容量为 1，是否超容量？")
    for q in qs:
        a = answer(q, store=s)
        note = [t for t in a.trace if t.startswith("time:")]
        print(f"{q}\n  → {a.verdict:<15} {note or '（未读到时点，按历史峰值）'}")
        print(f"  {a.text.splitlines()[0][:88]}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
