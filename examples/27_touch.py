"""N49 / D-62：峰值必须能被证据解释——零长度接触。

`_overlaps` 只报**有长度**的交叠，`_peak` 按**覆盖**采样。两条闭区间
`[0,5]` 与 `[5,10]` 在 5 这一刻确实同时被两列车占用，峰值是 2，但交叠长度是 0。
老正文于是这样说话：

    同时占用峰值 2，容量 1；交叠：无交叠
    余量 -1 列（超员 1 列）

一句话里既说超员、又说没有交叠。结论没错，证据自己打自己。

本单元不改判定，只补一类证据：**在哪儿撞上了**（`touches`）与**重叠了多久**（`pairs`）
分开说。

跑：python examples/27_touch.py
"""

from tfm.check.core import CheckResult, Interval, _overlaps, _peak, _touches, check_text
from tfm.explain.render import render_check
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

CLOSED_MEET = "B—C 区段容量为 1，T1 占用 [0,5]，T2 占用 [5,10]，是否超容量？"
HALF_MEET = "B—C 区段容量为 1，T1 占用 [0,5)，T2 占用 [5,10)，是否超容量？"
POINT = "B—C 区段容量为 1，T1 占用 [0,10]，T2 占用 [5,5]，是否超容量？"
NORMAL = "B—C 区段容量为 1，T1 占用 [0,5)，T2 占用 [3,8)，是否超容量？"


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def show(tag, q):
    r = check_text(q)
    print(f"\n[{tag}] {q}")
    print(f"  判定 {r.status} ｜ peak={r.proof.get('peak')} ｜ "
          f"pairs={r.proof.get('pairs')} ｜ touches={r.proof.get('touches')}")
    for line in render_check(r).splitlines():
        print(f"  {line}")


def store(*facts):
    s = FactStore()
    for f in facts:
        s.add(Fact.from_ast(parse(f"fact {f};")[0].atom))
    return s


rule("一、两条判据：长度 vs 覆盖")
iv = {"T1": Interval(0, 5, lc=True, rc=True, src="text"),
      "T2": Interval(5, 10, lc=True, rc=False, src="text")}
print(f"  T1 = {iv['T1'].render()}  T2 = {iv['T2'].render()}")
print(f"  _overlaps → {_overlaps(iv)}   （要“有长度”才算交叠）")
print(f"  _touches  → {_touches(iv)}   （长度 0，但那一刻两条都覆盖）")
print(f"  _peak     → {_peak(iv)}       （按覆盖采样）")
print("  → 峰值 2 是覆盖口径的结论；pairs 空是长度口径的结论。两者都对，只是各答了一半。")

rule("二、改前的正文（复现语句）")
print("  同时占用峰值 2，容量 1；交叠：无交叠")
print("  余量 -1 列（超员 1 列）")
print("  ↑ 用户核对时只能认为系统算错了。")

rule("三、改后的正文")
show("双闭相接", CLOSED_MEET)

rule("四、该报的一个都不多报")
for tag, q in (("半开相接", HALF_MEET), ("正常重叠", NORMAL), ("点窗落在窗内", POINT)):
    show(tag, q)
print("\n  半开相接 `[0,5)` 与 `[5,10)`：5 这一刻只有 T2 占用，峰值 1，不该报冲突。")
print("  点窗 `[5,5]`：长度 0，但 5 这一刻两条都在区内，确实撞上了。")

rule("五、pairs 与 touches 各管一件事")
r = check_text("B—C 区段容量为 1，T1 占用 [0,7]，T2 占用 [3,10]，T3 占用 [7,7]，是否超容量？")
print(f"  pairs   = {r.proof.get('pairs')}   ← 重叠了多久")
print(f"  touches = {r.proof.get('touches')}  ← 在哪儿撞上了")
for line in render_check(r).splitlines():
    print(f"  {line}")

rule("六、库路径同构（库窗按半开读，所以通常没有接触）")
st = store("HasSectionCapacity(Section_BC, 1)",
           "Occupancy(T1, Section_BC, 0, 5)", "Occupancy(T2, Section_BC, 5, 10)")
from tfm.check.kb import check_capacity_kb
r = check_capacity_kb(st, section="Section_BC")
print(f"  库相接 → {r.status} ｜ peak={r.proof.get('peak')} ｜ touches={r.proof.get('touches')}")
win = {"T1": Interval(0, 5, lc=True, rc=True, src="text"),
       "T2": Interval(5, 10, lc=True, rc=False, src="text")}
r2 = check_capacity_kb(store("HasSectionCapacity(Section_BC, 1)"),
                       section="Section_BC", windows=win)
print(f"  题面给闭窗 → {r2.status} ｜ touches={r2.proof.get('touches')}")
print("  同一个键名，两条路径同构；差别只在窗怎么读（库没有开闭字段）。")

rule("七、解释不了就说解释不了")
res = CheckResult("capacity", "CONFLICT", ("space",),
                  {"peak": 2, "capacity": 1, "pairs": [], "slack": -1.0},
                  "同时占用峰值 2 超过容量 1")
print("  人为造一个「峰值 2 但没有交叠也没有接触」的结果：")
for line in render_check(res).splitlines():
    print(f"  {line}")
print("  理论上出不来；真出来时必须自己承认，而不是让读者去猜。")

rule("八、能说什么、不能说什么")
for line in (
    "能说：闭区间端点相接现在会明说是「单点重合」，不再同时说「无交叠」。",
    "能说：判定口径没动，补的是证据。",
    "不能说：容量分析已完整——只补了零长度接触这一种缺口。",
    "不能说：峰值口径统一了——_overlaps（长度）与 _peak（覆盖）仍是两套，只是加了桥。",
    "不能说：三条以上同点重合也报清楚了——只给两两组合。",
):
    print(f"  · {line}")
