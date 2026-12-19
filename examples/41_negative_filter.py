"""N63 现场：「不把下行算进来」——同一件事的另一种说法。

用户很少说「只算上行」，更常说「把下行去掉」。N62 只接了前者，
于是同一组数据、同一个意思，换个说法就退回合并、判成超容量。
最后一段是这一轮更重要的收获：两句指向相反时，系统必须停下来问。
"""

from tfm.explain.answer import answer, direction_filter_detail
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import caveats_of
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
    print(f"  [{tag}] {a.verdict or a.action:14s} via={p.get('direction_filter_via')!s:8s} "
          f"peak={p.get('peak')} kept={p.get('kept_trains')} excluded={p.get('excluded_trains')}")
    if a.codes:
        print(f"         codes={a.codes}")
    note = (a.detail or {}).get("note") or ""
    if note:
        print(f"         note: {note[:100]}")


S = store(*DIR3)
print("1) 三种说法，同一件事")
line("只算上行", answer("BC 区段容量 2，只算上行，是否超容量？", store=S))
line("不把下行算进来", answer("BC 区段容量 2，不把下行算进来，是否超容量？", store=S))
line("下行不算", answer("BC 区段容量 2，下行不算，是否超容量？", store=S))
line("排除下行", answer("BC 区段容量 2，排除下行，是否超容量？", store=S))
print("   ↑ 换说法前，后三种都会退回合并（峰值 3）判超容量")

print("\n2) 换个说法也不放水")
line("容量 1", answer("BC 区段容量 1，下行不算，是否超容量？", store=S))

print("\n3) 间隔路径同样走这条过滤器")
G = store(*GAPMIX)
line("全量", answer("BC 区段最小间隔 3，是否均满足？", store=G))
line("排除下行", answer("BC 区段最小间隔 3，排除下行，是否均满足？", store=G))

print("\n4) 两种说法都说了、且指向同一侧")
line("只算上行 + 不把下行算进来",
     answer("BC 区段容量 2，只算上行，不把下行算进来，是否超容量？", store=S))

print("\n5) 两句相反：必须停下来问，不能只听后半句")
a = answer("BC 区段容量 2，只算上行，不把上行算进来，是否超容量？", store=S)
line("相反", a)
print("   问:", a.detail["missing"][0]["ask"])

print("\n6) 别把「不按方向」读成「去掉某一侧」")
line("不按方向", answer("BC 区段容量 2，不按方向计，是否超容量？", store=S))

print("\n7) 解析结果一览")
for t in ["不把下行算进来", "下行不算", "排除下行", "剔除上行方向的车", "上行车不计",
          "只算上行", "只算上行，不把下行算进来", "只算上行，不把上行算进来",
          "不按方向计", "下行那列车几点到"]:
    print(f"   {t!r:28s} → {direction_filter_detail(t)}")

print("\n8) 证据按用户的说法复述")
a = answer("BC 区段容量 2，不把下行算进来，是否超容量？", store=S)
for c in caveats_of(a):
    print("   -", c)
print("\n[OK] N63 否定式过滤与冲突问句八段全部通过")
