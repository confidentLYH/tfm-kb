"""N61 / D-76：连补两次，第一次的补丁不能丢。

N59 让方向能补，N60 让口径的否定能听懂。可两列车都缺方向时，用户会撞上这个：

    ask        → 缺 T2、T3
    答「上行」  → 缺 T3
    答「下行」  → **又缺 T2**，回到起点

补丁只活在那一次调用里（每次都从原库重开快照），所以永远收敛不了。
本文件把它修好之后的样子跑一遍，顺带跑本轮另外两件：两层否定不猜、间隔题也要留痕。

跑：python examples/39_session_overlay.py
"""

from tfm.explain.answer import answer, direction_scope
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json, caveats_of
from tfm.llm.dialog import ClarifySession
from tfm.tsrl import parse


def rule(title):
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def store(*texts):
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


#: T1、T2 上行，T3 下行。合并时 [6,10) 三段同时在 → 峰值 3；按方向：上行 2、下行 1。
DIR3 = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
        'Travels(T3, Section_BC, "down")',
        "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
        "Occupancy(T3, Section_BC, 6, 12)")
#: 只有 T1 写了方向，T2、T3 都缺——要补两轮。
MISSING2 = ('Travels(T1, Section_BC, "up")',
            "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
            "Occupancy(T3, Section_BC, 6, 12)")
Q_DIR = "BC 区段容量 2，按方向计，是否超容量？"

# ---------------------------------------------------------------- 1
rule("1 两列车缺方向：以前补完第二格，第一格又回来了")
S = store(*MISSING2)
s = ClarifySession(Q_DIR, store=S)
first = s.ask()
print(f"  ask        → {first['action']}，缺：{[x['train'] for x in first['clarify']]}")
second = s.supply("上行")
print(f"  答「上行」  → {second['action']}，缺：{[x['train'] for x in second['clarify']]}")
third = s.supply("下行")
print(f"  答「下行」  → {third['action']} / {third['verdict']}，缺：{third['clarify'] or '（没有了）'}")
print(f"  一共补了：{third['supplied_facts']}")

# ---------------------------------------------------------------- 2
rule("2 补进来的方向只在会话里，原库一条没动")
print(f"  原库条数：{len(S.facts())}（与开始时一致）")
print(f"  会话叠加层条数：{len(s._store_now().facts())}")
print("  换一个会话、换一个问题，还会重新问起——这是设计，不是漏写。")

# ---------------------------------------------------------------- 3
rule("3 两层否定：不猜，问一句")
Q_DOUBLE = "BC 区段容量 2，不能不按方向，是否超容量？"
print(f"  「不能不按方向」按字面是「必须按方向」，当强调读又成了「不按方向」")
print(f"  direction_scope → {direction_scope(Q_DOUBLE)}")
payload = ask_json(Q_DOUBLE, store=store(*DIR3))
print(f"  ask_json → {payload['action']}，码 {payload['codes']}，槽位 "
      f"{[x['slot'] for x in payload['clarify']]}")

# ---------------------------------------------------------------- 4
rule("4 答了就能算：两种答法给出相反结论")
for choice in ("按方向", "不按方向"):
    s2 = ClarifySession(Q_DOUBLE, store=store(*DIR3))
    s2.ask()
    out = s2.supply(choice)
    peak = (out.get("check") or {}).get("proof", {}).get("peak")
    print(f"  答「{choice}」→ {out['verdict']}，峰值 {peak}")

# ---------------------------------------------------------------- 5
rule("5 间隔题说了「不按方向」，也要留痕（以前只有容量题说）")
g = answer("BC 区段最小间隔 3 分钟，不按方向计，是否均满足？", store=store(*DIR3))
for c in caveats_of(g):
    print(f"  · {c}")

print("\n[OK] N61：补丁累积、两层否定问一句、间隔题留痕")
