"""N46 / D-59：一条窗的容量题，问得出、答得上。

旧版遇到「只有一条占用窗」时说的是：

    C 至少两条占用窗（各自的起止时刻）

三处都不对：区段被截成一个字母 `C`（题面写的是 `B—C`）、要求用户**造**一条数据、
用户明说「只有这一列车」时这句话一个字都没变。

本单元改三件事：问句用人话、先问「还有没有别的车」、答「没有」就能判
（结论带 `partial_occupancy`，边界写进 caveat）。

跑：python examples/24_single_window.py
"""

from tfm.explain import answer
from tfm.llm.contract import ask_json
from tfm.llm.dialog import ClarifySession, SupplyRejected


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def show(tag, q):
    p = ask_json(q)
    slots = p.get("clarify") or []
    print(f"{tag}")
    print(f"  {q}")
    print(f"  动作 {p['action']} ｜ 结论 {p['verdict']} ｜ 码 {p['codes']}")
    for s in slots:
        print(f"  要问：{s['ask']}")
        print(f"        槽位 {s['slot']} ｜ 对象 {s.get('label')}")
    if not slots:
        print(f"  正文：{p['answer'].splitlines()[0]}")
    for c in p.get("caveats") or []:
        print(f"  · {c}")


# ================================================================ ① 问句：旧 vs 新
rule("① 旧问句的三处毛病（对着探针实测的输出看）")

print("旧：C 至少两条占用窗（各自的起止时刻）")
print("    ↑ ① 区段 B—C 被截成一个字母 ② 要用户造第二条窗 ③ 不认「只有这一列车」")
print()
p = ask_json("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
print("新：", p["clarify"][0]["ask"])
print("    ↑ 区段照用户写的说，问题只有一个，答案是「有 / 没有」")


# ================================================================ ② 一条窗先问车
rule("② 一条占用窗：先问「还有没有别的车」")
show("容量题", "B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
show("间隔题", "B—C 区段最小间隔 3，T1 占用 [0,5)，是否满足？")


# ================================================================ ③ 答「没有」就能判
rule("③ 答「没有」：单窗可判，但结论带边界")
p = ask_json("B—C 区段容量为 1，T1 占用 [0,5)，本区段只有这一列车，是否超容量？")
proof = (p["check"] or {}).get("proof") or {}
print(f"  动作 {p['action']} ｜ 结论 {p['verdict']} ｜ 码 {p['codes']}")
print(f"  峰值 {proof.get('peak')} ｜ 容量 {proof.get('capacity')} ｜ "
       f"登记窗数 {proof.get('occupancy_count')} ｜ 声明来源 {proof.get('sole_train_source')}")
for c in p["caveats"]:
    print(f"  · {c}")

print()
p = ask_json("B—C 区段最小间隔 3，T1 占用 [0,5)，只有这一列车，是否满足？")
proof = (p["check"] or {}).get("proof") or {}
print(f"间隔题：结论 {p['verdict']} ｜ 码 {p['codes']} ｜ 比较了 {proof.get('compared')} 对")
print("  一列车没有「两车之间」，所以间隔约束无从违反——这句话必须说出来，")
print("  否则「0 对可比」会被读成「比过了，都没问题」。")


# ================================================================ ④ 答「有」：请给窗
rule("④ 答「有」：不替你猜那条窗，直接要")
s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
s.ask()
for raw in ("有", "大概吧"):
    try:
        s.supply(raw)
    except SupplyRejected as exc:
        print(f"  答「{raw}」→ 拒收 {exc.reason}：{exc.hint}")


# ================================================================ ⑤ 零窗：要一条，不要两条
rule("⑤ 一条窗都没有：要一条，不要两条")
show("零窗", "B—C 区段容量为 1，是否超容量？")


# ================================================================ ⑥ 说「要澄清」就不许空列表
rule("⑥ 说了要澄清，就不许列不出要问什么")
p = ask_json("T1 在 B—C 区段占用多少？")
print(f"  动作 {p['action']} ｜ clarify = {p['clarify']}")
print("  旧版这里是空列表：正文说「还需要占用起始时刻」，结构化字段什么都没有，")
print("  上游只能当「没得问」处理。现在它问出同一件事，且给了槽位名。")


# ================================================================ ⑦ 库路径：内部名不再泄露
rule("⑦ 库路径：`Section_BC` 不再出现在问句里")
from tfm.bench.verifiable import CASES, _answer_of  # noqa: E402

case = next(c for c in CASES if c["id"] == "cap-22")
p = _answer_of(case)
print(f"  题库题 {case['id']}：{case['question']}")
print(f"  动作 {p['action']} ｜ 问句 {p['clarify'][0]['ask']}")
print("  旧版是：Section_BC 至少两条占用窗（各自的起止时刻）")


# ================================================================ ⑧ 不能说的话
rule("⑧ 不能说的话")
for line in (
    "不能说「单窗问题解决了」——靠用户确认，系统自己判不了。",
    "不能说「只有一列车时结论可靠」——只对已登记的这 1 条窗可靠。",
    "不能说「问句质量有客观标准」——机检只查有没有泄露标识符。",
    "不能说「系统能自动补全占用信息」——它只会问，不会补。",
    "不能说「clarify=[] 已全面消除」——只在能抽到车名/区段时兜底。",
):
    print("  -", line)
