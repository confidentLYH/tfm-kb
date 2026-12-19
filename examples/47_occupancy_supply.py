"""示例 47：缺占用窗的那一格，现在能补了（N70 / D-85）。

之前系统问「BC 区段上属于上行的占用窗（起止时刻）」，用户答什么都进不去——
`occupancy` 属 `NEEDS_LIBRARY`，`converse` 静默停在 `clarify`。
这轮给它开了补事实通道：认 `T5 占用 [8,9)`，写进会话叠加层，再重判。
"""

from __future__ import annotations

from tfm.bench.verifiable import _facts
from tfm.explain.answer import answer
from tfm.llm.dialog import converse

BASE = _facts((
    'Travels(T3, Section_BC, "down")',
    "Occupancy(T3, Section_BC, 6, 12)",
))
Q = "BC 区段容量 2，只算上行，是否超容量？"


def show(title, question, answers, store=BASE):
    p = converse(question, answers, store=store)
    print(f"\n--- {title}")
    print(f"  答：{answers}")
    print(f"  结论：{p['action']} / {p['verdict']} {p['codes']}")
    print(f"  补了：{p.get('supplied_facts')}")
    for t in p.get("turns") or []:
        if t.get("role") == "reject":
            print(f"  拒收：{t['reason']} — {t['hint']}")


print("起点：库里只有下行 T3")
r0 = answer(Q, store=BASE)
print(f"  {r0.verdict} {r0.codes}")
print(f"  追问：{r0.detail['missing'][0]['ask']}")

print("\n[1] 补一条窗 → 不再「一列都不剩」，变成「只剩一列」")
show("一条", Q, {"occupancy": "T5 占用 [8,9)"})

print("\n[2] 连补两条 → 判得出来")
show("两条", Q, {"occupancy": ["T5 占用 [8,9)", "T6 占用 [8.5,9.5)"]})

print("\n[3] 同样两条，容量 1 → 超了")
show("容量 1", "BC 区段容量 1，只算上行，是否超容量？",
     {"occupancy": ["T5 占用 [8,9)", "T6 占用 [8.5,9.5)"]})

print("\n[4] 闭区间拒收：`[8,9]` 含 9 点，`[8,9)` 不含，差一个点就可能改结论")
show("闭区间", Q, {"occupancy": "T5 占用 [8,9]"})

print("\n[5] 库里已有同车同段窗 → 不覆盖")
show("已存在", Q, {"occupancy": "T3 占用 [1,2)"})

print("\n[6] 原库没被改：换个会话照样从头问")
print(f"  {answer(Q, store=BASE).verdict} {answer(Q, store=BASE).codes}")

print("\n[OK] 47_occupancy_supply")
