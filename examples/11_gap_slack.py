"""N33 示例：间隔检查不只回答"过没过"，还回答"还剩多少"。

    $env:PYTHONPATH="src;."; python examples/11_gap_slack.py

余量 = 实际 − 要求。正数＝富余，0＝恰好卡在门槛，负数＝违规模。
没有可比的对时是 None，不是 0——这两句差别很大。
"""

from __future__ import annotations

from tfm.check import check_gap_kb
from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse


def store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def show(title: str, facts: list[str], question: str) -> None:
    print(f"== {title} ==")
    print(answer(question, store=store(*facts)).text)
    print()


def main() -> int:
    occ = "Occupancy({t}, Section_BC, {a}, {b})"

    show("1 富余：T2 在 T1 走后 5 小时才进来（要求 3，余量 +2）",
         [occ.format(t="T1", a=10, b=20), occ.format(t="T2", a=25, b=30)],
         "BC 区段最小间隔 3，还剩多少余量？")

    show("2 恰好卡住：间隔正好 3，判定通过但一点余地都没有",
         [occ.format(t="T1", a=10, b=20), occ.format(t="T2", a=23, b=30)],
         "BC 区段最小间隔 3，是否满足？")

    show("3 不足：间隔只有 2，余量 −1（要推迟 1 小时才合规）",
         [occ.format(t="T1", a=10, b=20), occ.format(t="T2", a=22, b=30)],
         "BC 区段最小间隔 3，是否满足？")

    show("4 无定义：两段都是同一列车，同车分段不算间隔，所以不报余量",
         [occ.format(t="T1", a=10, b=20), occ.format(t="T1", a=25, b=30)],
         "BC 区段最小间隔 3，还剩多少余量？")

    print("== 5 直接看 proof 里的字段 ==")
    s = store(occ.format(t="T1", a=10, b=20), occ.format(t="T2", a=25, b=30))
    r = check_gap_kb(s, section="Section_BC", min_gap=3)
    print(f"  status={r.status} compared={r.proof['compared']} "
          f"min_slack={r.proof['min_slack']} tightest={r.proof['tightest']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
