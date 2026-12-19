"""N30 示例：问句里的时刻会被读出来，自动定位区段。

    $env:PYTHONPATH="src;."; python examples/08_time_in_question.py

知识库：T1 在 8–12 时跑 BC（限 120），14–18 时跑 XY（限 80），速度 100 km/h。
同一句"T1 速度 100 km/h，是否超速"，只是把时刻写在问句里——

- "9 时" → 在 BC，限 120 → 不超速
- "下午 3 点" → 15 时，在 XY，限 80 → 超速
- "3 时"  → 不在任何占用窗内 → "不在轨道上就谈不上超速"
- 不写时刻 → 保守取最严（80）→ 判超速，并说明这是保守口径

注意刻度假设：库里的时刻是数值，本仓库夹具按**小时**写，故"15 时"→15.0、"14:30"→14.5。
因此"25 时"不会被读成时刻（24 小时制里没有 25 点）——这是有意为之，见 `docs/N30_DESIGN.md` §4。
"""

from __future__ import annotations

from tfm.explain.answer import answer
from tfm.explain.timeparse import parse_time
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

BASE = ["HasTrainSpeed(T1, 100)",
        "Occupancy(T1, Section_BC, 8, 12)", "Occupancy(T1, Section_XY, 14, 18)",
        "SectionSpeedLimit(Section_BC, 120)", "SectionSpeedLimit(Section_XY, 80)"]


def store() -> FactStore:
    s = FactStore()
    for t in BASE:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def main() -> int:
    s = store()

    print("== 1 时刻解析（读不出就不猜）==")
    for t in ("15 时", "14:30", "15 时半", "下午 3 点", "晚上 8 点", "凌晨 2 点",
              "25 时", "4 小时后", "132 时"):
        print(f"  {t:<10} → {parse_time(t)}")
    print()

    print("== 2 同一问句，时刻写在问句里 ==")
    for q in ("T1 速度记为 100 km/h，9 时是否超速？",
              "T1 速度记为 100 km/h，下午 3 点是否超速？",
              "T1 速度记为 100 km/h，3 时是否超速？",
              "T1 速度记为 100 km/h，是否超速？"):
        a = answer(q, store=s)
        note = [x for x in a.trace if x.startswith("time:")]
        print(f"  {q}")
        print(f"    → {a.verdict:<15} {note or '（未从题面读到时刻）'}")
        print(f"    {a.text.splitlines()[0][:76]}")
    print()

    print("== 3 显式参数优先于题面 ==")
    a = answer("T1 速度记为 100 km/h，下午 3 点是否超速？", store=s, as_of=9)
    print(f"  题面说 15 时，调用方指定 as_of=9 → {a.verdict}（9 时在 BC，限 120）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
