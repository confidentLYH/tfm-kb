"""N28 示例：超速提问在三种情形下分别走哪条路。

    $env:PYTHONPATH="src;."; python examples/06_speed_qa.py

同一个知识库（T1 在区段 BC 上，区段限速 120），问三句话：

1. 题面给全了速度和限速 → 走文本路径，结果与库无关；
2. 题面只给速度 → 走知识库；
3. 库声明"BC 限速来源已封闭"后，题面只给速度、库里也没限速 → 明确回答
   "该位置不设限速"，而不是含糊的"缺限速"。
"""

from __future__ import annotations

from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

BASE = ["HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
        "SectionSpeedLimit(Section_BC, 120)"]


def build(*extra: str) -> FactStore:
    s = FactStore()
    for t in (*BASE, *extra):
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def show(q: str, store: FactStore) -> None:
    a = answer(q, store=store)
    src = [t for t in a.trace if t.startswith("check:source")]
    print(f"问：{q}")
    print(f"  判定：{a.verdict}   来源：{src or '（未走检查层）'}")
    print(f"  回答：{a.text.splitlines()[0][:78]}")
    print()


def main() -> int:
    store = build()
    show("T1 速度记为 132 km/h，限速 120 km/h，是否超速？", store)   # 题面齐 → 文本
    show("T1 速度记为 132 km/h，是否超速？", store)                 # 缺限速 → 库

    closed = FactStore()
    for t in ("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
              "LimitsClosed(Section_BC)"):
        closed.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    show("T1 速度记为 100 km/h，是否超速？", closed)                 # 封闭且无限速
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
