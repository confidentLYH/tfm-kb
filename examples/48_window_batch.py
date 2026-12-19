"""示例 48：库里一条占用窗都没有时，能补一批窗了（N71 / D-86）。

N70 开的是「库里别的车有窗、就差一格」；这一轮开的是**库空**：
`BC 区段上一列车的占用起止时刻`。

改之前实测过三件事，这个示例把它们逐条摆出来：
  补一条 → 原地打转（答了等于没答）
  补两条 → 判出来了，但没记账、没说是补的、判定依据从库偷换成题面
  只写区间不写车次 → 拼出「BC 区段 占用 [0,5)」这种主体错位的假话
"""

from __future__ import annotations

from tfm.bench.verifiable import _facts
from tfm.explain.answer import answer
from tfm.llm.dialog import ClarifySession, converse

EMPTY = _facts(('Travels(T1, Section_BC, "up")',))
Q = "BC 区段容量 2，是否超容量？"


def show(title, question, answers, store=EMPTY):
    p = converse(question, answers, store=store)
    print(f"\n--- {title}")
    print(f"  答：{answers}")
    print(f"  结论：{p['action']} / {p['verdict']} {p['codes']}")
    print(f"  补了：{p.get('supplied_facts')}")
    for t in p.get("turns") or []:
        if t.get("role") == "reject":
            print(f"  拒收：{t['reason']} — {t['hint']}")


print("起点：库里有方向、没有任何占用窗")
r0 = answer(Q, store=EMPTY)
print(f"  {r0.verdict} {r0.codes}")
print(f"  追问：{r0.detail['missing'][0]['ask']}")

print("\n[1] 补一条 → 前进到「还有别的车吗」，不再原地打转")
s = ClarifySession(Q, store=EMPTY)
s.ask()
p = s.supply("T1 占用 [0,5)")
print(f"  结论：{p['action']} / {p['verdict']} {p['codes']}")
print(f"  下一问：{p['clarify'][0]['ask']}")
print(f"  题面没被改：{s.question == Q}")
print(f"  caveat：{p['caveats'][-1]}")

print("\n[2] 再答「没有」→ 判出来了，但结论只对这一条窗成立")
p2 = s.supply("没有")
print(f"  结论：{p2['action']} / {p2['verdict']} {p2['codes']}")
print(f"  正文：{(p2.get('answer') or '').splitlines()[1]}")

print("\n[3] 一次给两条 → 直接判，省掉一轮")
show("两条", Q, {"window_fix": "T1 占用 [0,5)，T2 占用 [3,8)"})

print("\n[4] 容量 1，同样两条 → 超了")
show("容量 1", "BC 区段容量 1，是否超容量？",
     {"window_fix": "T1 占用 [0,5)，T2 占用 [3,8)"})

print("\n[5] 省掉「占用」也认：`T1 [0,5)，T2 [3,8)`")
show("省字", Q, {"window_fix": "T1 [0,5)，T2 [3,8)"})

print("\n[6] 只给区间不给车次 → 拒收，不再拼「BC 区段 占用 [0,5)」")
show("没车次", Q, {"window_fix": "[0,5)"})

print("\n[7] 闭区间 → 拒收（`Occupancy/4` 没有开闭位，差一个点可能改结论）")
show("闭区间", Q, {"window_fix": "T1 占用 [0,5]"})

print("\n[8] 一批里有一条坏 → 整批不收，一条都不注入")
show("半批坏", Q, {"window_fix": "T1 占用 [0,5)，T2 占用 [9,8)"})

print("\n[9] 原库一个字节没动：换个会话照样从头问")
r9 = answer(Q, store=EMPTY)
print(f"  {r9.verdict} {r9.codes} / {r9.detail['missing'][0]['slot']}")

print("\n[OK] 48_window_batch")
