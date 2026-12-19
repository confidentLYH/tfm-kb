"""N58 / D-73：缺方向的时候，要说清缺的是**哪一段**。

N57 让「按方向计」真的生效了，代价是拒判变多：只要有一列车在库里没写方向，
整题就只能拒判。可拒判的正文原来只写「有段方向未知」——

    按方向计容量，但有段方向未知；不猜方向、也不混算双向

用户能读到「有段未知」，却看不见**是哪一段**，也不知道该补什么。更糟的是这两个
码（`direction_unknown` / `direction_malformed`）当时没进政策表，`action_for`
把它们当「解释一下」处理，最后落到兜底的 `refuse`——正文只有「本次不作答」。

跑：python examples/36_direction_missing.py
"""

from tfm.check import check_capacity_kb
from tfm.check.core import Interval
from tfm.explain.policy import CODE_POLICY, PRECEDENCE, action_for
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json
from tfm.llm.dialog import ClarifySession, SupplyRejected
from tfm.tsrl import parse


def rule(title):
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def store(*texts):
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


#: T1 有方向，T2 没有——按方向计必然缺一格。
HALF = ('Travels(T1, Section_BC, "up")',
        "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)")
Q = "BC 区段容量 2，按方向计，是否超容量？"

# ---------------------------------------------------------------- 1
#: D-72（N57）版本里这句话的字面量，原文照抄（改前 `kb.py` 的 note）。
OLD_NOTE = "按方向计容量，但有段方向未知；不猜方向、也不混算双向"

rule("1 老账：拒判只说了「有段」，没说「哪段」")
r = check_capacity_kb(store(*HALF), section="Section_BC", capacity=2, direction_aware=True)
print(f"  改前（D-72 版本）正文 = {OLD_NOTE}")
print("  改前 missing 槽位      = ()   ← 一个槽位都没给，用户无从作答")
print(f"\n  改后 codes = {r.codes}")
print(f"  改后正文   = {r.note}")
print(f"  改后槽位   = {[m['slot'] for m in r.missing]}")
print("\n  两句话的差别就在括号里：不点名的时候，T1 缺和 T2 缺长得一模一样。")

# ---------------------------------------------------------------- 2
rule("2 现在：正文点名，槽位点名，两处都指同一列车")
print(f"  {r.note}")
for m in r.missing:
    print(f"    槽位 {m['slot']:<10} target={m['target']:<12} ask=「{m['ask']}」")
    print(f"    label = {m['label']}")
print(f"\n  proof.missing_direction = {r.proof['missing_direction']}")
print(f"  proof.malformed_direction = {r.proof['malformed_direction']}")
print("  T1 有方向、T2 没有，所以只点 T2——不点「所有段」，也不替 T2 猜一个方向。")

# ---------------------------------------------------------------- 3
rule("3 政策：这两个码以前掉进兜底 refuse，现在明确是 clarify")
print(f"  {'码':<22}{'动作':<10}理由")
for code in ("direction_unknown", "direction_malformed"):
    act, why = CODE_POLICY[code][0], CODE_POLICY[code][1]
    print(f"  {code:<22}{act:<10}{why[:40]}")
print(f"\n  action_for({{'direction_unknown'}}) = {action_for({'direction_unknown'})}")
print("  未登记的码 → action_for 返回 explain → answer 层落到兜底 refuse，")
print("  正文退化成「本次不作答」——用户看不到问题出在哪，这正是要避免的。")
print(f"\n  先后次序：same_train_overlap → direction_unknown → kb_disagrees")
print(f"  PRECEDENCE[18:22] = {PRECEDENCE[18:22]}")

# ---------------------------------------------------------------- 4
rule("4 写坏了 ≠ 没写：认不出的方向词单独一个码")
ODD = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "sideways")',
       "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)")
r2 = check_capacity_kb(store(*ODD), section="Section_BC", capacity=2, direction_aware=True)
print(f"  codes = {r2.codes}")
print(f"  malformed = {r2.proof['malformed_direction']}   missing = {r2.proof['missing_direction']}")
print(f"  ask = 「{r2.missing[0]['ask']}」")
print("\n  两者都拒判，但原因不同：一个是「库里没这条」，一个是「写了但读不懂」。")
print("  分开报，用户才知道该补一条还是该改一条。")

# ---------------------------------------------------------------- 5
rule("5 能问，但不能靠补一句话解决——拒收，而且要说清")
sess = ClarifySession(Q, store=store(*HALF))
first = sess.ask()
print(f"  第一轮 action={first['action']}  槽位={[s['slot'] for s in first['clarify']]}")
try:
    sess.supply("T2 是上行")
except SupplyRejected as exc:
    print(f"  补「T2 是上行」→ 拒收 reason={exc.reason} slot={exc.slot}")
    print(f"    {exc.hint}")
print(f"  拒收之后仍在等这一格：{[s['slot'] for s in sess.ask()['clarify']]}")
print("\n  为什么不受理：「T2 是上行」得落成一条 Travels 事实；补全层只会往题面追加")
print("  一句陈述，检查层不会从中文里读方向。说能补就是骗人，所以拒收并说明改哪里。")

# ---------------------------------------------------------------- 6
rule("6 不许外溢：不问方向的同一组数据，照旧直接答")
d = ask_json("BC 区段容量 2，是否超容量？", store=store(*HALF))
print(f"  题面没写「按方向」→ action={d['action']} verdict={d['verdict']} "
      f"峰值={d['check']['proof']['peak']}")
print("  缺方向这件事只在「要求按方向」时才成为问题；不要求的时候，它就是两段普通占用窗。")

print("\n[OK] N58：缺方向时说清是哪一段、缺还是写坏；能问不代劳；不问方向的老问句一字不改")
