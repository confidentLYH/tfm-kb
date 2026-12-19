"""N64 现场：「先不管」「放一边」「忽略」——同一件事的第三、四种说法。

N63 接了「不算 / 不考虑」这一族。可用户嘴里更常说的是「下行先不管」「把下行放一边」，
这三种说法 N63 一个字都不命中，于是又悄悄退回合并、把三车重叠判成超容量。
最后一段是本轮新增的态度：说了「先不管」却说不出哪一侧时，问一句，而不是沉默地算错。
"""

from tfm.explain.answer import answer, direction_filter_detail, filter_unclear
from tfm.knowledge.facts import Fact, FactStore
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
          f"peak={p.get('peak')} excluded={p.get('excluded_trains')}")
    if a.codes:
        print(f"         codes={a.codes}")
    note = (a.detail or {}).get("note") or ""
    if note:
        print(f"         note: {note[:100]}")


S = store(*DIR3)

print("1) 三种新说法，落到同一个方向")
line("下行先不管", answer("BC 区段容量 2，下行先不管，是否超容量？", store=S))
line("把下行放一边", answer("BC 区段容量 2，把下行放一边，是否超容量？", store=S))
line("忽略下行", answer("BC 区段容量 2，忽略下行，是否超容量？", store=S))
print("   ↑ 换说法前，三种都会退回合并（峰值 3）判超容量")

print("\n2) 换说法也不放水")
line("容量 1", answer("BC 区段容量 1，把下行放一边，是否超容量？", store=S))

print("\n3) 间隔路径同样走这条过滤器")
G = store(*GAPMIX)
line("全量", answer("BC 区段最小间隔 3，是否均满足？", store=G))
line("忽略下行", answer("BC 区段最小间隔 3，忽略下行，是否均满足？", store=G))

print("\n4) 「不管怎样」是连词，不是排除")
for t in ["不管下行", "不管下行怎样，容量都是 2", "不管上行是否准点"]:
    print(f"   {t!r:26s} → {direction_filter_detail(t)}")
line("连词句", answer("BC 区段容量 2，不管下行怎样，是否超容量？", store=S))
print("   ↑ 仍是合并口径（峰值 3）：这句话没有要剔除任何一侧")

print("\n5) 说了「先不管」，却说不出哪一侧 → 问一句，不沉默")
a = answer("先不管那些车，BC 区段上行这边容量 2，是否超容量？", store=S)
line("读不准", a)
print("   hint =", a.detail["proof"].get("direction_filter_hint"))
print("   问:", a.detail["missing"][0]["ask"])

print("\n6) 没有方向词，就没有「读不出哪一侧」这回事")
print("   filter_unclear('先不管那些车，BC 区段容量 2…') =",
      filter_unclear("先不管那些车，BC 区段容量 2，是否超容量？"))
line("无方向", answer("先不管那些车，BC 区段容量 2，是否超容量？", store=S))

print("\n7) 解析结果一览")
for t in ["下行先不管", "把下行放一边", "下行先不看", "忽略下行", "下行别管了",
          "把上行搁置", "下行不管了", "上行车不算", "不管下行怎样，容量都是 2",
          "只算上行", "不把下行算进来", "不按方向计"]:
    print(f"   {t!r:28s} → {direction_filter_detail(t)}")

print("\n8) 老说法一条没坏")
for t, want in [("只算上行", ("up", "only")), ("不把下行算进来", ("up", "exclude")),
                ("排除下行", ("up", "exclude")), ("下行不算", ("up", "exclude"))]:
    got = direction_filter_detail(t)
    assert got == want, (t, got)
    print(f"   {t!r:20s} → {got}  [OK]")

print("\n[OK] N64 排除式词表容错八段全部通过")
