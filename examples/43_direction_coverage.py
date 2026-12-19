"""示例 43：方向性说法的覆盖表（N66 / D-81）。

演示三件事：
1. `X 之外` = 只算 X（D-81 之前读反，会剔掉 X）；
2. `除了 X` 与 `除了 X 外` 只差一个字，方向相反；
3. 连词「不管下行怎样」不能被当成排除。
"""

from __future__ import annotations

from tfm.bench.cases_direction import DIR3
from tfm.bench.direction_phrases import PHRS, by_family
from tfm.bench.verifiable import _facts
from tfm.explain.answer import answer
from tfm.explain.direction_text import direction_filter_detail

STORE = _facts(DIR3)


def show(text: str) -> None:
    q = f"BC 区段容量 2，{text}，是否超容量？"
    keep, via = direction_filter_detail(q)
    res = answer(q, store=STORE)
    print(f"  {text:<16} → 保留={str(keep):<5} 来源={str(via):<8} 结论={res.verdict}")


print("[1] 「X 之外」= 只算 X")
show("上行之外不算")
show("上行以外都不算")
show("除下行外")

print("\n[2] 「除了 X」与「除了 X 外」方向相反（只差一个字）")
show("除了下行")
show("除了下行外")

print("\n[3] 连词不是排除")
show("不管下行怎样")
show("不管下行有多少车")

print("\n[4] 本轮补的说法")
for t in ("除了下行", "除去下行", "把下行剔掉", "下行不用算",
          "下行不看了", "下行可以忽略", "就按上行算"):
    show(t)

print("\n[5] 覆盖表规模")
fams = by_family()
print(f"  共 {len(PHRS)} 条说法，{len(fams)} 个族：")
for fam, items in fams.items():
    print(f"    {fam:<8} {len(items):>2} 条")

print("\n[OK] 43_direction_coverage")
