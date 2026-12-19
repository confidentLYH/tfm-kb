"""N60 / D-75：「不按方向」被当成了「按方向」。

N57 让口径词生效，可识别只问「有没有出现」，不问前面有没有「不」：

    容量 2，按方向计   → 按方向算，峰值 2 → 不超（对）
    容量 2，不按方向计 → 也按方向算，峰值 2 → 不超（错，真实峰值 3）

用户明说不要分开算，系统偏分开算，一条超容量被答成「不超」。这是「该报的不报」，
不报错、不拒判，比拒判难发现得多。

跑：python examples/38_direction_negation.py
"""

from tfm.explain.answer import direction_scope, strip_scope
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json, caveats_of
from tfm.llm.dialog import ClarifySession, SupplyRejected
from tfm.tsrl import parse
from tfm.explain.answer import answer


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
S = store(*DIR3)

# ---------------------------------------------------------------- 1
rule("1 加一个「不」字，结论必须翻过来")
for q in ("BC 区段容量 2，按方向计，是否超容量？",
          "BC 区段容量 2，不按方向计，是否超容量？"):
    a = answer(q, store=S)
    print(f"  {q}\n    → {a.verdict}，峰值 {a.detail['proof']['peak']}，口径={direction_scope(q)}")
print("\n  以前两行结论一样（都 `ENTAILED`、峰值都 2）——那句「不」被吃掉了。")

# ---------------------------------------------------------------- 2
rule("2 为什么是「该报的不报」而不是「多报」")
print("  三列车：T1[0,10) 上行、T2[5,15) 上行、T3[6,12) 下行。")
print("  [6,10) 这一刻三段同时在库里——段上真有三列车。")
print("  用户说「不按方向」，就是让你按这个事实算：3 > 2，超容量。")
print("  系统分开算，只看到上行 2 列恰好等于容量，于是回一句「不超」。")
print("  这种错不会报错、不会拒判，用户看不到任何异常——所以它比拒判危险。")

# ---------------------------------------------------------------- 3
rule("3 说了「不按方向」要留痕：证据里能看见")
a = answer("BC 区段容量 2，不按方向计，是否超容量？", store=S)
print(f"  verdict = {a.verdict}")
print(f"  proof.direction_scope = {a.detail['proof'].get('direction_scope')}")
print(f"  caveats = {caveats_of(a)}")
print("\n  没提口径的题（默认合并）不写这条——不替默认口径邀功。")
print(f"  对照：proof.direction_scope = {answer('BC 区段容量 2，是否超容量？', store=S).detail['proof'].get('direction_scope')}")

# ---------------------------------------------------------------- 4
rule("4 一句话里又要又不要：不替用户选，问一句")
Q_BOTH = "BC 区段容量 2，按方向计，不按方向计，是否超容量？"
sess = ClarifySession(Q_BOTH, store=S)
first = sess.ask()
slot = (first.get("clarify") or [{}])[0]
print(f"  action = {first['action']}　口径 = {direction_scope(Q_BOTH)}")
print(f"  槽位   = {slot.get('slot')}｜「{slot.get('ask')}」")
for word in ("不按方向", "按方向"):
    s2 = ClarifySession(Q_BOTH, store=S)
    s2.ask()
    out = s2.supply(word)
    print(f"  答「{word}」→ {out['verdict']}；改写后题面：{s2.question}")
print("\n  改写而不是追加：两种口径同时在场的题面，答几遍都还是「矛盾」。")
try:
    s3 = ClarifySession(Q_BOTH, store=S)
    s3.ask()
    s3.supply("看情况")
except SupplyRejected as exc:
    print(f"  答「看情况」→ 拒收 {exc.reason}：{exc.hint}")

# ---------------------------------------------------------------- 5
rule("5 顺带修好的一半：题面自带窗 + 不按方向")
q_win = ("T1 占用 [0,10)，T2 占用 [5,15)，T3 占用 [6,12)，"
         "BC 区段容量 2，不按方向计，是否超容量？")
a = answer(q_win, store=S)
print(f"  {a.verdict}（峰值 {a.detail['proof']['peak']}，来源 {a.detail['proof']['occupancy_source']}）")
print("  题面自己有窗，本来就没有「每段属于哪个方向」这回事；")
print("  以前这里按方向算，反而会拒判要方向——现在按合并直接算。")
print(f"  同样的句子说「按方向」：{answer(q_win.replace('不按方向计', '按方向计'), store=S).action}"
      "（仍然拒判要方向，这一侧本轮没动）")

# ---------------------------------------------------------------- 6
rule("6 摘口径的副作用：只摘口径，不动列车方向")
print(f"  原句：{Q_BOTH}")
print(f"  摘后：{strip_scope(Q_BOTH)}")
keep = "T1 上行、T2 下行，容量 2，是否超容量？"
print(f"  「{keep}」→ 「{strip_scope(keep)}」（描述列车的方向不能摘）")

print("\n[OK] N60：「不按方向」不再被读成「按方向」；口径矛盾问一句并能收敛；题面窗这一侧也顺手修好")
