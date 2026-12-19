"""N59 / D-74：方向能补了——补的是事实，不是一句话。

N58 把「缺哪一格」问得清清楚楚，然后……把答案退回去（`needs_library`）。
问得清却不听，多轮对话就是假的。

本轮开第二条补全通道：回答不往题面里塞（检查层读不到中文方向），而是落成一条
`Travels(T2, Section_BC, "up")` 事实，在**会话快照**上重判。

跑：python examples/37_direction_supply.py
"""

from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json
from tfm.llm.dialog import SUPPLIABLE, SUPPLIABLE_FACT, ClarifySession, SupplyRejected
from tfm.tsrl import parse


def rule(title):
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def store(*texts):
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


#: T1 上行、T2 没有方向；两车占用 [0,10) 与 [5,15) 有重叠。
HALF = ('Travels(T1, Section_BC, "up")',
        "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)")
Q2 = "BC 区段容量 2，按方向计，是否超容量？"
Q1 = "BC 区段容量 1，按方向计，是否超容量？"

# ---------------------------------------------------------------- 1
rule("1 起点：问得清，而且知道该给哪列车补")
s0 = store(*HALF)
sess = ClarifySession(Q2, store=s0)
first = sess.ask()
slot = first["clarify"][0]
print(f"  action = {first['action']}")
print(f"  问句   = 「{slot['ask']}」")
print(f"  train  = {slot['train']}   target = {slot['target']}")
print("\n  车名是**结构化字段**，不是从问句里正则抠出来的——问句会改措辞，车名是数据。")

# ---------------------------------------------------------------- 2
rule("2 答了就听：补进去，立刻重判")
out = sess.supply("上行")
print(f"  supply('上行') → {out['action']} / {out['verdict']}")
print(f"  supplied_facts = {out['supplied_facts']}")
print(f"  caveat         = {out['caveats'][-1]}")
print(f"  turns 末条     = role={out['turns'][-1]['role']} slot={out['turns'][-1]['slot']}")
print("\n  同一句话在 N58 里会被拒收（`needs_library`）——问得清却答不动，那一轮的对话是假的。")

# ---------------------------------------------------------------- 3
rule("3 方向真的进了计算：同一组数据，答案不同结论相反")
for word in ("上行", "下行"):
    s = ClarifySession(Q1, store=store(*HALF))
    s.ask()
    r = s.supply(word)
    print(f"  容量 1，答「{word}」→ {r['verdict']:<9} "
          f"分方向峰值 {r['check']['proof']['peak_by_direction']}")
print("\n  这题是专门为「补了到底算没算」设计的：只换容量、只换答案，结论一正一反。")
print("  如果补进去的方向只被记下来、没进计算，两行会一样。")

# ---------------------------------------------------------------- 4
rule("4 只活在会话：调用方的库一个字都不变")
s1 = store(*HALF)
before = len(s1)
sess2 = ClarifySession(Q2, store=s1)
sess2.ask()
sess2.supply("上行")
print(f"  补完：调用方 store 事实数 {before} → {len(s1)}")
again = ClarifySession(Q2, store=s1)
print(f"  换一个会话再问一次：action = {again.ask()['action']}（还会问）")
print("\n  补全不能有副作用：这一问补的东西，不该带到下一问里去。")

# ---------------------------------------------------------------- 5
rule("5 三种不给过：整句不认、冲突不覆盖、写坏可替换")
bad = ClarifySession(Q2, store=store(*HALF))
bad.ask()
try:
    bad.supply("T2 是上行")
except SupplyRejected as exc:
    print(f"  ① 「T2 是上行」→ 拒收 {exc.reason}")
    print(f"     {exc.hint}")

s2 = store(*HALF)
conf = ClarifySession(Q2, store=s2)
conf.ask()
s2.add(Fact.from_ast(parse('fact Travels(T2, Section_BC, "down");')[0].atom))
try:
    conf.supply("上行")
except SupplyRejected as exc:
    print(f"\n  ② 会话期间库里被补了相反方向 → 拒收 {exc.reason}")
    print(f"     {exc.hint}")

odd = store(*HALF, 'Travels(T2, Section_BC, "sideways")')
fix = ClarifySession(Q2, store=odd)
print(f"\n  ③ 库里写着 sideways → ask 的 codes = {fix.ask()['check']['codes']}")
r = fix.supply("下行")
print(f"     答「下行」→ {r['verdict']}｜{r['caveats'][-1]}")
print("     （替换的是会话快照；会话之外那条坏数据还在，没被悄悄改掉）")

# ---------------------------------------------------------------- 6
rule("6 分类与题库：两条通道分开，题库两题都收敛")
print(f"  SUPPLIABLE（追加一句话）= {SUPPLIABLE}")
print(f"  SUPPLIABLE_FACT（追加一条事实）= {SUPPLIABLE_FACT}")
print("  两条通道不能混：往题面塞「T2 是上行」，检查层读不到，会变成「答了还在问同一格」。")

import importlib  # noqa: E402

bench = importlib.import_module("tfm.bench.verifiable")
rows = {r["id"]: r for r in bench.run()["rows"]}
for cid in ("dir-cap-03", "dir-cap-04"):
    r = rows[cid]
    print(f"  {cid}: 结论 {r['verdict']} → 补一句 → resolved={r['resolved']}")
print(f"  可补题 {bench.run()['metrics']['n_suppliable']} 道，"
      f"收敛率 {bench.run()['metrics']['resolved_after_supply_rate']}")

print("\n[OK] N59：方向能补，补的是 Travels 事实；只活在会话；整句不认、冲突不覆盖、写坏可替换")
