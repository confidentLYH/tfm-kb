"""N32 示例：同一个"超容量"，两种口径，同一套措辞规则。

    $env:PYTHONPATH="src;."; python examples/10_wording.py

以前容量超限会被说成"知识自相矛盾"——那是守门器判"库里两条事实互相打脸"的说法。
容量超限其实是"同时占用超过容量"，数据本身一致。措辞错了，读的人会去查数据而不是查调度。
"""

from __future__ import annotations

from tfm.explain.answer import answer
from tfm.explain.render import verdict_zh
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

BASE = ["Occupancy(T1, Section_BC, 10, 20)",
        "Occupancy(T2, Section_BC, 12, 16)"]


def store() -> FactStore:
    s = FactStore()
    for t in BASE:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def main() -> int:
    s = store()
    print("== 1 容量超限：说「约束被违反」，不说「知识矛盾」==")
    for q in ("BC 区段容量为 1，是否超容量？",
              "BC 区段在 15 时容量为 1，是否超容量？"):
        print(answer(q, store=s).text)
        print()

    print("== 2 守门器的 CONFLICT 仍是「知识自相矛盾」（语义没变）==")
    print(f"  verdict_zh('CONFLICT') = {verdict_zh('CONFLICT')}")
    print()

    print("== 3 间隔不足也是「约束被违反」==")
    print(answer("BC 区段最小间隔 3，是否满足？", store=s).text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
