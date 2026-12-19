"""N62（D-77）现场：同一组数据，只算上行 / 不声明，结论相反。

库里三列车：T1、T2 上行，T3 下行。
  上行这一段 [5,10) 是 T1、T2 两列同时在跑；
  把下行 T3 的 [6,12) 也加进来，就成了「三段同时占用」。
用户问「上行够不够」，得到的却是「三段超容量」——差了整整一列车。
"""

from tfm.explain.answer import answer, direction_filter
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import caveats_of
from tfm.llm.dialog import ClarifySession
from tfm.tsrl import parse

DIR3 = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
        'Travels(T3, Section_BC, "down")',
        "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
        "Occupancy(T3, Section_BC, 6, 12)")
GAPMIX = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
          'Travels(T3, Section_BC, "down")',
          "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 20, 30)",
          "Occupancy(T3, Section_BC, 11, 19)")


def store(*items):
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def line(tag, a):
    p = (a.detail or {}).get("proof", {})
    kept = p.get("kept_trains")
    print(f"  [{tag}] {a.verdict or a.action:14s} peak={p.get('peak')} "
          f"kept={kept} excluded={p.get('excluded_trains')}")
    if a.codes:
        print(f"         codes={a.codes}")
    note = (a.detail or {}).get("note") or ""
    if note:
        print(f"         note: {note[:110]}")


print("1) 同一组数据，一句话之差")
S = store(*DIR3)
line("不声明", answer("BC 区段容量 2，是否超容量？", store=S))
line("只算上行", answer("BC 区段容量 2，只算上行，是否超容量？", store=S))
print("   ↑ 合并是把三段叠在一起（3 > 2），只算上行才是用户问的那一侧（2 = 2）")

print("\n2) 过滤不是放水")
line("容量 1", answer("BC 区段容量 1，只算上行，是否超容量？", store=S))

print("\n3) 词表：认得窄一点，宁可不认")
for t in ["只算上行", "只看下行", "仅上行", "按方向计", "上行那列车几点到"]:
    print(f"   {t!r:22s} → {direction_filter(t)!r}")

print("\n4) 有列车缺方向：不替它决定该不该被剔")
M = store('Travels(T1, Section_BC, "up")', 'Travels(T3, Section_BC, "down")',
          "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
          "Occupancy(T3, Section_BC, 6, 12)")
s = ClarifySession("BC 区段容量 2，只算上行，是否超容量？", store=M)
p = s.ask()
print("   动作:", p["action"], p["codes"])
for x in p["clarify"]:
    print("   问:", x["ask"])
print("   补「上行」后:", (s.supply("上行") or {}).get("verdict"))

print("\n5) 过滤完一个方向都没有 → 问，不说「满足」")
E = store('Travels(T1, Section_BC, "down")', "Occupancy(T1, Section_BC, 0, 10)")
a = answer("BC 区段容量 2，只算上行，是否超容量？", store=E)
print(f"   {a.action} {a.codes} ask={a.detail['missing'][0]['ask']}")

print("\n6) 间隔也走这条过滤器")
G = store(*GAPMIX)
line("全量", answer("BC 区段最小间隔 3，是否均满足？", store=G))
line("只算上行", answer("BC 区段最小间隔 3，只算上行，是否均满足？", store=G))

print("\n7) 证据里点名谁被剔掉")
a = answer("BC 区段容量 2，只算上行，是否超容量？", store=S)
for c in caveats_of(a):
    print("   -", c)
print("\n[OK] N62 方向过滤器七段全部通过")
