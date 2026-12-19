"""N52 / D-65 / D-66 / D-67：三件小事——入口认得出、出口说得清、证据读得准。

都不改判定逻辑，只改「能不能读懂」：

1. **A（D-65）**：`最小间隔为 3` / `间隔是 3` / `间隔：3` / `间隔不少于 3` 以前被判成
   「题面未给间隔值」——用户给了，系统说没给。
2. **B（D-66）**：两条窗重叠时间隔是负数。负数不是「挨太近」，是「两车同时占着这一段」。
3. **C（D-67）**：`peak` 按段、`slack` 按列车，两个口径必须写进证据，不能让人猜。

跑：python examples/30_entry_counts.py
"""

from tfm.check.core import check_text
from tfm.check.kb import check_capacity_kb, check_gap_kb
from tfm.explain import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def gap(*windows, head="最小间隔 3"):
    return f"B—C 区段{head}。" + "".join(w + "，" for w in windows) + "是否满足？"


def store(*texts):
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


W = ("T1 占用 [0,10)", "T2 占用 [12,20)")     # 真实间隔 2，要求 3 → 违规

# ---------------------------------------------------------------- 1
rule("1 A：同一个人话，六种写法")
print("  题面一致，只换阈值的说法（真实间隔 2，要求 3）：\n")
print(f"  {'写法':<16}{'判定':<16}{'取到的 min_gap'}")
print(f"  {'-' * 16}{'-' * 16}{'-' * 14}")
for head in ("最小间隔 3", "至少间隔 3", "最小间隔不低于 3",
             "最小间隔为 3", "间隔是 3", "间隔：3", "间隔不少于 3"):
    r = check_text(gap(*W, head=head))
    print(f"  {head:<16}{r.status:<16}{r.proof.get('min_gap')}")

print("\n  改之前：后四种全部 NOT_APPLICABLE「题面未给间隔值」")
print("  原因：正则在「间隔」与数字之间只允许 至少/不小于/不低于/≥，没有系词")

# ---------------------------------------------------------------- 2
rule("2 A：放宽不等于乱认——窗够时仍说满足")
ok = gap("T1 占用 [0,10)", "T2 占用 [20,30)", head="最小间隔为 3")
r = check_text(ok)
print(f"  {ok}")
print(f"  → {r.status}：{r.note}")

# ---------------------------------------------------------------- 3
rule("3 A：只写「最小间隔」不写数，仍然是「你没给」")
noval = "B—C 区段最小间隔是多少。T1 占用 [0,10)，T2 占用 [20,30)，是否满足？"
r = check_text(noval)
print(f"  {noval}")
print(f"  → {r.status} ｜ {r.note} ｜ 缺口 {[s['slot'] for s in r.missing]}")

# ---------------------------------------------------------------- 4
rule("4 B：包住 ≠ 挨太近")
inside = gap("T1 占用 [0,20)", "T2 占用 [5,10)")
r = check_text(inside)
print(f"  {inside}")
print(f"  → {r.status} ｜ min_slack={r.proof['min_slack']}（负）")
print(f"  → overlaps={r.proof.get('overlaps')} ｜ tight={r.proof.get('tight')}")
print(f"  正文：{r.note}")
print("\n  改之前：「1 对跨车占用间隔不足 3」——读起来像两车挨得太近")
print("  实际是 T2 整段在 T1 里面：两车同时占着 B—C 区段")

# ---------------------------------------------------------------- 5
rule("5 B：三种情形的措辞")
for tag, wins in (("差 1（真·间隔不足）", ("T1 占用 [0,10)", "T2 占用 [11,20)")),
                  ("差 0（首尾相接）", ("T1 占用 [0,10)", "T2 占用 [10,20)")),
                  ("部分交叠", ("T1 占用 [0,12)", "T2 占用 [8,20)"))):
    r = check_text(gap(*wins))
    print(f"  {tag:<20} min_slack={r.proof['min_slack']:<6g} {r.note}")

print("\n  混合（既重叠又有不够）：")
mix = gap("T1 占用 [0,20)", "T2 占用 [5,10)", "T3 占用 [21,30)")
r = check_text(mix)
print(f"    → {r.note}")

# ---------------------------------------------------------------- 6
rule("6 B：判定不变——重叠不升级成 CONFLICT")
r = check_text(inside)
print(f"  status={r.status} ｜ codes={r.codes}")
print("  为什么：容量允许时两车同区段共存是合法的（复线），间隔题通常不给容量，")
print("  拿不准就不升级，只把话说准。")

# ---------------------------------------------------------------- 7
rule("7 B：渲染层分成两行")
print(answer(inside).text)

# ---------------------------------------------------------------- 8
rule("8 C：peak 按段、slack 按列车——把口径写进证据")
cap = "B—C 区段容量 1。T1 占用 [0,10)，T1 占用 [3,8)，是否超容量？"
r = check_text(cap)
print(f"  {cap}")
print(f"  → {r.status}")
print(f"    peak={r.proof['peak']}（按段）｜ peak_trains={r.proof['peak_trains']}（按列车）")
print(f"    slack={r.proof['slack']} ｜ slack_basis={r.proof['slack_basis']}")
print(f"  正文：{r.note}")

norm = "B—C 区段容量 2。T1 占用 [0,10)，T2 占用 [5,15)，是否超容量？"
r2 = check_text(norm)
print(f"\n  正常两车（两数相等）：peak={r2.proof['peak']} peak_trains={r2.proof['peak_trains']}")
print("  改之前：两数相等时 peak_trains 不写，读者无从确认 peak 的口径")

# ---------------------------------------------------------------- 9
rule("9 C：库路径同一套键")
s = store("HasSectionCapacity(Section_BC, 2)",
          "Occupancy(T1, Section_BC, 0, 10)",
          "Occupancy(T2, Section_BC, 5, 15)")
r3 = check_capacity_kb(s, section="Section_BC")
print(f"  peak={r3.proof['peak']} peak_trains={r3.proof['peak_trains']} "
      f"slack={r3.proof['slack']} slack_basis={r3.proof['slack_basis']}")

s2 = store("Occupancy(T1, Section_BC, 0, 20)", "Occupancy(T2, Section_BC, 5, 10)")
r4 = check_gap_kb(s2, section="Section_BC", min_gap=3)
print(f"\n  库路径间隔：{r4.note}")
print(f"  overlaps={r4.proof.get('overlaps')}")

print("\n[OK] 30_entry_counts")
