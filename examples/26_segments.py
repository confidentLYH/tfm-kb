"""N48 / D-61：题面里同一列车的第二条窗，是**第二段**，不是「改前面那条」。

旧实现的错法：`_windows` 用 `dict[车名]` 收窗，同车再写一条就把前一条冲掉。
硬证据——

    B—C 区段容量为 1，T1 占用 [0,5)，T2 占用 [3,8)，T1 占用 [10,15)，是否超容量？

改前只剩 `T1 [10,15)` 与 `T2 [3,8)`，两条不重叠 → 峰值 1 → `ENTAILED`；
实际上 `T1 [0,5)` 与 `T2 [3,8)` 在 [3,5) 上重叠，峰值 2 → `CONFLICT`。
**同一道题写不写 T1 的第二段，结论相反。**

本单元定：检查层一律**按段**算（`T1#1`、`T1#2`），「改」只发生在多轮补充层——
用户在回答「请给一条窗」时写的窗，是对已有窗的改写，那句话的上下文只有 dialog 知道。

跑：python examples/26_segments.py
"""

from tfm.check.core import _base, _seg_label, _windows, check_text
from tfm.explain import answer
from tfm.llm.contract import ask_json
from tfm.llm.dialog import ClarifySession, converse

STACK = ("B—C 区段容量为 1，T1 占用 [0,5)，T2 占用 [3,8)，"
         "T1 占用 [10,15)，是否超容量？")
GAP_SAME = "B—C 区段最小间隔 3，T1 占用 [0,5)，T1 占用 [6,7)，是否满足？"
GAP_CROSS = "B—C 区段最小间隔 3，T1 占用 [0,5)，T1 占用 [6,7)，T2 占用 [7,8)，是否满足？"


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def show(tag, q):
    p = ask_json(q)
    print(f"\n[{tag}] {q}")
    print(f"  动作 {p['action']} ｜ 结论 {p['verdict']} ｜ 码 {p['codes']}")
    if p["answer"]:
        for line in p["answer"].splitlines():
            print(f"  {line}")
    print(f"  正文里有没有内部段号：{'有' if '#' in p['answer'] else '没有'}")


rule("一、按段解析：同车两条窗各算一段")
w = _windows("T1 占用 [0,5)，T2 占用 [3,8)，T1 占用 [10,15)")
for name, it, regime in w:
    print(f"  {name:<6} {it.render():<10} regime={regime}")
print(f"\n  单段不编号：{[n for n, _i, _r in _windows('T1 占用 [0,5)')]}")
print(f"  _base('T1#2') = {_base('T1#2')} ｜ _seg_label('T1#2') = {_seg_label('T1#2')}")

rule("二、硬证据：同车第二段写不写，结论相反")
r = check_text(STACK)
print(f"  三窗 → {r.status} ｜ 峰值 {r.proof['peak']} ｜ 窗 {list(r.proof['bounds'])}")
r2 = check_text("B—C 区段容量为 1，T1 占用 [10,15)，T2 占用 [3,8)，是否超容量？")
print(f"  去掉 T1 第一段 → {r2.status} ｜ 峰值 {r2.proof['peak']}")
print("  同一批占用数据，只因为漏了一条窗，结论从「超容量」变成「满足」。")
show("容量多段", STACK)

rule("三、同车两段重叠：峰值算 2，不抹平")
r = check_text("B—C 区段容量为 1，T1 占用 [0,10)，T1 占用 [3,8)，是否超容量？")
print(f"  {r.status} ｜ 峰值 {r.proof['peak']}")
print("  同一列车不可能同时占两段——这是数据写错了。算成峰值 2 才能暴露它，"
      "\n  压成一条就等于替用户把错误藏起来。")

rule("四、间隔：同车分段之间不比，跨车才比")
for tag, q in (("同车两段", GAP_SAME), ("再加一列车", GAP_CROSS)):
    r = check_text(q)
    print(f"\n[{tag}] {q}")
    print(f"  {r.status} ｜ compared={r.proof['compared']} ｜ "
          f"violations={r.proof['violations'] or '无'}")
print("\n  compared 只数跨车对：同车分段在物理上就是同一列车的前后两段，")
print("  拿它跟自己的另一段比间隔，比的是折返时间，不是追踪间隔。")

rule("五、显示层：正文说人话，proof 留机器名")
p = ask_json(GAP_CROSS)
print(p["answer"])
print(f"\n  proof 里的违规对 = {p['check']['proof']['violations'][0][:2]}（机器名，给程序对账）")

rule("六、只有一段的车不编号")
p = ask_json("B—C 区段最小间隔 1，T1 占用 [0,5)，T2 占用 [6,9)，是否满足？")
print(f"  {[l for l in p['answer'].splitlines() if '最紧' in l][0]}")

rule("七、多轮里写同车窗 = 改那条，不是加一段")
s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,0)，T2 占用 [3,8)，是否超容量？")
first = s.ask()
print(f"  首轮：{first['action']} ｜ 要问 {[x['slot'] for x in first['clarify']]}")
out = s.supply("T1 占用 [20,25)")
print(f"  补「T1 占用 [20,25)」后：{out['verdict']}")
train, old, new = out["turns"][-1]["replaced"][0]
print(f"  记录：改写 {train} 的窗，「{old}」→「{new}」")
for c in out["caveats"]:
    if "改成" in c:
        print(f"  caveat：{c}")
print(f"  题面现在的窗：{[n for n, _i, _r in _windows(s.question)]}")

rule("八、一次给多条：本来就能受理，提示里要说出来")
p = ask_json("B—C 区段容量为 1，是否超容量？")
slot = [x for x in p["clarify"] if x["slot"] == "window_fix"][0]
print(f"  问法：{slot['ask']}")
out = converse("B—C 区段容量为 1，是否超容量？",
               {"window_fix": ["T1 占用 [0,5)", "T2 占用 [3,8)"]})
print(f"  一次给两条 → {out['verdict']} ｜ 轮数 {len(out['turns'])}")

rule("九、能说什么、不能说什么")
for line in (
    "能说：题面写同车两条窗时，两段都参与计算，不再被静默吞掉。",
    "能说：多轮补同车窗是改写，并且会明说改掉了哪条。",
    "不能说：同车多段分析已完成——只做到了按段计数与不计同车间隔，没有折返/交路语义。",
    "不能说：写两条同车窗一定是两段——多轮里那条是「改」。",
    "不能说：数据异常会被报出来——同车两段重叠只算峰值 2，不单独提示。",
):
    print(f"  · {line}")
