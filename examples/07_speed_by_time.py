"""N29 示例：同一句话，问不同时刻，答案不同——因为列车换了区段。

    $env:PYTHONPATH="src;."; python examples/07_speed_by_time.py

知识库：T1 在 10–20 时跑 BC（限 120），20–30 时跑 XY（限 80），速度 100 km/h。
同样是"T1 速度 100，是否超速"：

1. 15 时 → 在 BC，限 120 → 不超速；
2. 25 时 → 在 XY，限 80 → 超速；
3. 5 时 → 不在任何占用窗内 → "不在轨道上就谈不上超速"，不是"缺数据"；
4. 不给时刻 → 保守取全库最严（80）→ 判超速，并说明这是保守口径。
"""

from __future__ import annotations

from tfm.check import check_speed_kb
from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

BASE = ["HasTrainSpeed(T1, 100)",
        "Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_XY, 20, 30)",
        "SectionSpeedLimit(Section_BC, 120)", "SectionSpeedLimit(Section_XY, 80)"]
Q = "T1 速度记为 100 km/h，是否超速？"


def store() -> FactStore:
    s = FactStore()
    for t in BASE:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def case(s: FactStore, at: float | None) -> None:
    r = check_speed_kb(s, train="T1", as_of=at, text_speed=100)
    where = "未给时刻" if at is None else f"{at:g} 时"
    sec = "、".join(r.proof.get("sections") or []) or "（无）"
    lim = r.proof.get("limit_kmh")
    print(f"  {where:<8} 所在区段 {sec:<22} 限速 {('%g' % lim) if lim else '—':<5}"
          f" → {r.status:<15} {'/'.join(r.codes) or '-'}")
    print(f"           {r.note}")
    print()


def main() -> int:
    s = store()
    print("同一问句：" + Q)
    print()
    for at in (15, 25, 5, None):
        case(s, at)

    a = answer(Q, store=s, as_of=15)
    print("经解释层（as_of=15）：", a.verdict,
          "|", [t for t in a.trace if t.startswith("check:source")])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
