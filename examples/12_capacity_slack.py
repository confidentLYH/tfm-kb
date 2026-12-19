"""N34 示例：容量检查也回答"还剩几列"。

    $env:PYTHONPATH="src;."; python examples/12_capacity_slack.py

余量 = 容量 − 占用。0 是满员，负数是超员。
**余量不是可加车数**：它只说瞬时空位，不说能不能塞进一列从头跑到尾的车。
"""

from __future__ import annotations

from tfm.check import check_capacity_kb
from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

TWO = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)")


def store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def show(title: str, question: str) -> None:
    print(f"== {title} ==")
    print(answer(question, store=store(*TWO)).text)
    print()


def main() -> int:
    show("1 超员：容量 1、峰值 2，余量 −1", "BC 区段容量为 1，是否超容量？")
    show("2 满员：容量 2、峰值 2，余量 0（再多一列即超）", "BC 区段容量为 2，是否超容量？")
    show("3 有余量：容量 3、峰值 2，余量 1（但不等于可加车）", "BC 区段容量为 3，是否超容量？")

    print("== 4 两个口径的余量可以不同 ==")
    s = store(*TWO)
    peak = check_capacity_kb(s, section="Section_BC", capacity=3)
    at30 = check_capacity_kb(s, section="Section_BC", capacity=3, as_of=30)
    print(f"  峰值口径 slack={peak.proof['slack']:g}（peak={peak.proof['peak']}）")
    print(f"  30 时口径 slack={at30.proof['slack']:g}（count={at30.proof['count']}）")
    print("  两个数都对——答的不是同一个问题：前者问最挤，后者问此刻。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
