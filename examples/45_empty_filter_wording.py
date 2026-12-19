"""示例 45：过滤后一列都不剩时，说清是谁被剔了（N68 / D-83）。

N67 修的是「只剩一列却说得像库里缺车」；这一轮修的是**更彻底的一种抹除**：
库里明明有车，是过滤器按方向剔掉的，答复却只说「这个方向一条都没有」。
用户看不出自己的车去哪了，还读到「空真」这种内部术语。
"""

from __future__ import annotations

from tfm.bench.verifiable import _facts
from tfm.explain.answer import answer

DOWN_ONE = _facts((
    'Travels(T3, Section_BC, "down")',
    "Occupancy(T3, Section_BC, 6, 12)",
))
DOWN_TWO = _facts((
    'Travels(T3, Section_BC, "down")',
    'Travels(T4, Section_BC, "down")',
    "Occupancy(T3, Section_BC, 6, 12)",
    "Occupancy(T4, Section_BC, 7, 9)",
))
EMPTY = _facts(())


def show(title, text, store):
    r = answer(text, store=store)
    print(f"\n--- {title}")
    print(f"  题面：{text}")
    print(f"  结论：{r.verdict}  码：{r.codes}")
    print(f"  说明：{(r.detail or {}).get('note')}")
    for m in (r.detail or {}).get("missing") or []:
        print(f"  追问：{m.get('ask')}")


print("[1] 库里 1 条，是下行 → 说清「是它被我剔了」")
show("1 条", "BC 区段容量 2，只算上行，是否超容量？", DOWN_ONE)

print("\n[2] 库里 2 条 → 两条都点出来，别只说「这个方向没有」")
show("2 条", "BC 区段容量 2，只算上行，是否超容量？", DOWN_TWO)

print("\n[3] 用户说「下行不算」→ 复述也这么说，不改口")
show("exclude", "BC 区段容量 2，下行不算，是否超容量？", DOWN_ONE)

print("\n[4] 题面自己写的窗被剔空 → 说「你写的这几条不是这个方向」")
show("题面窗", "BC 区段容量 2，只算上行，T3 占用 [6,12)，是否超容量？", DOWN_ONE)

print("\n[5] 对照：库里本来就一条窗都没有 → 这句话仍然准确，不改")
show("库空", "BC 区段容量 2，只算上行，是否超容量？", EMPTY)

print("\n[6] 对照：N67 的「只剩一列」措辞没被这轮影响")
from tfm.bench.cases_direction import DIR3  # noqa: E402

show("1 列", "BC 区段容量 2，只算下行，是否超容量？", _facts(DIR3))

print("\n[OK] 45_empty_filter_wording")
