"""N57 / D-72：口径要从题面说出来，方向仍然只从库里读。

N20（D-28）把「按方向计」做成了 `direction_aware=True`——一个**程序参数**。
自然语言入口 `_kb_check` 从来不传它，于是：

    「BC 区段容量 2，按方向计，是否超容量？」  → 峰值 3，违规
    「BC 区段容量 2，是否超容量？」            → 峰值 3，违规

两句话一字之差，结论一模一样：用户在题面里说的话不算数，只有改代码才算数。

跑：python examples/35_direction_scope.py
"""

from tfm.check import check_capacity_kb
from tfm.check.core import Interval
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json
from tfm.tsrl import parse


def rule(title):
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def store(*texts):
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


#: T1、T2 上行，T3 下行；容量 2。
#: 不分方向：[6,10) 上三段同时占用 → 峰值 3 → 超员 1 列。
#: 按方向：上行 2 列、下行 1 列，各自没超 → 不违规。
MIXED = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
         'Travels(T3, Section_BC, "down")',
         "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
         "Occupancy(T3, Section_BC, 6, 12)")

# ---------------------------------------------------------------- 1
rule("1 老账：口径只能靠改代码，题面说什么都不算数")
S = store(*MIXED)
q_on = "BC 区段容量 2，按方向计，是否超容量？"
q_off = "BC 区段容量 2，是否超容量？"
old = check_capacity_kb(S, section="Section_BC", capacity=2)
print("  旧入口（自然语言）里，题面那句话从来没被读过：")
print(f"    check_capacity_kb(..., capacity=2)                  → 峰值 {old.proof['peak']}，direction_aware={old.proof['direction_aware']}")
print("  唯一能改口径的办法是调用代码自己加开关：")
for flag in (False, True):
    r = check_capacity_kb(S, section="Section_BC", capacity=2, direction_aware=flag)
    print(f"    direction_aware={str(flag):<5} → 峰值 {r.proof['peak']}，{r.status}")
print("\n  也就是说：同一句「按方向计」，用户在题面里说是废话，改一行代码才算数。")

# ---------------------------------------------------------------- 2
rule("2 现在：口径词进题面，两个结论分得开")
for q in (q_on, q_off):
    d = ask_json(q, store=S)
    p = d["check"]["proof"]
    scope = "按方向" if p["direction_aware"] else "全跨车对"
    print(f"\n  {q}")
    print(f"    口径 {scope}；峰值 {p['peak']}（分方向 {p.get('peak_by_direction')}）→ {d['verdict']}")
    print(f"    正文：{d['answer'].splitlines()[-1].strip()[:78]}")

# ---------------------------------------------------------------- 3
rule("3 证据不许与结论打架：跨方向的那一对不进 pairs")
d = ask_json(q_on, store=S)
p = d["check"]["proof"]
print(f"  pairs_by_direction = {p['pairs_by_direction']}")
print(f"  扁平 pairs          = {[[x[0], x[1]] for x in p['pairs']]}")
print("\n  T2（上行）与 T3（下行）在 [6,12) 确实同时占着这一段，")
print("  但按复线算它们各走各的道——把它们写进「交叠」就等于同时说「峰值 2」和「三车并发」。")

# ---------------------------------------------------------------- 4
rule("4 口径能选，方向不能猜：有一列车没写方向就拒判")
UNK = ('Travels(T1, Section_BC, "up")',
       "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)")
d = ask_json(q_on, store=store(*UNK))
print(f"  {d['verdict']}  codes={d['check']['codes']}")
print(f"  正文：{d['answer'].splitlines()[-1].strip()[:78]}")

# ---------------------------------------------------------------- 5
rule("5 间隔侧同一口径；题面自带窗时无法按方向比，直接拒判")
G = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "down")',
     "Occupancy(T1, Section_BC, 10, 12)", "Occupancy(T2, Section_BC, 12.5, 14)")
for q in ("BC 区段最小间隔 2，是否满足？", "BC 区段最小间隔 2，按方向计，是否满足？"):
    d = ask_json(q, store=store(*G))
    print(f"  {q:<34}{d['verdict']:<10}compared={d['check']['proof']['compared']}")
W = ask_json("BC 区段按方向计，T1 占用 [10,12)、T2 占用 [12.5,14)，最小间隔 2，是否满足？",
             store=store(*G))
print(f"\n  题面自带窗 + 按方向 → {W['verdict']} codes={W['check']['codes']}")
print("  题面的窗只写了车名与起止，没写这段属于上行还是下行；不猜，也就不答。")

# ---------------------------------------------------------------- 6
rule("6 别误伤：「上行」「下行」是描述列车，不是要求分开算")
q = "BC 区段容量 2，其中有三列车分别上行下行，是否超容量？"
d = ask_json(q, store=S)
print(f"  {q}")
print(f"    direction_aware={d['check']['proof']['direction_aware']}  "
      f"峰值 {d['check']['proof']['peak']}（模型默认仍混算双向）")
print("\n  口径词是一张窄名单：按方向 / 分方向 / 单方向 / 单向 / 上下行分别。")
print("  宁可窄——多认一个词，就会在用户没打算改口径时改掉结论。")

print("\n[OK] N57：说「按方向」才按方向；每个方向一张接触图，跨方向的对不进交叠；"
      "方向读不出来照旧拒判")
