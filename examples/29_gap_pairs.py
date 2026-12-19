"""N51 / D-64：间隔要按「全部跨车对」比，同车重叠不算满足。

旧实现比的是**按起点排序后的相邻对**，并且跳过同车对（D-25：同车两段是连续作业）。
两条放在一起就出了漏洞：`T1#1 — T1#2 — T2` 这条链上一跳过同车，
`T1#1` 与 `T2` 就**永远不比**。

    B—C 区段最小间隔 3。T1 占用 [0,20)，T1 占用 [10,15)，T2 占用 [21,30)，是否满足？
    旧：只比 T1#2(15) 与 T2(21) → 间隔 6，够 → ENTAILED「均满足」
    真：T1#1(20) 与 T2(21) 间隔 1，不足 3 → 应当违规

这不是误报，是把违规说成满足。本单元改成全部跨车对；同车两段重叠时判数据矛盾。

跑：python examples/29_gap_pairs.py
"""

from tfm.check.core import check_text
from tfm.check.kb import check_gap_kb
from tfm.explain import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def gap(*windows, need=3):
    return (f"B—C 区段最小间隔 {need:g}。" + "".join(w + "，" for w in windows)
            + "是否满足？")


def show(tag, q):
    r = check_text(q)
    print(f"\n[{tag}] {q}")
    print(f"  判定 {r.status} ｜ 码 {r.codes} ｜ 比较 {r.proof.get('compared')} 对")
    print(f"  min_slack={r.proof.get('min_slack')} ｜ tightest={r.proof.get('tightest')}")
    if r.proof.get("same_train_overlap"):
        print(f"  同车重复占用 {r.proof['same_train_overlap']}")
    print(f"  正文：{r.note}")
    return r


# ---------------------------------------------------------------- 1
rule("1 那条被漏判的题：同车两段把跨车对挤掉了")
MISSED = gap("T1 占用 [0,20)", "T1 占用 [10,15)", "T2 占用 [21,30)")
print("  排序后：T1#1[0,20) → T1#2[10,15) → T2[21,30)")
print("  旧实现只看相邻：(T1#1,T1#2) 同车跳过、(T1#2,T2) 间隔 6 够 → ENTAILED")
print("  但 T1#1 的止端 20 到 T2 的起端 21 只有 1，要求 3")

# ---------------------------------------------------------------- 2
rule("2 改后：T1#1 与 T2 被比到，违规报出来")
r = show("同车重叠 + 跨车违规", MISSED)
print()
print(answer(MISSED).text)

# ---------------------------------------------------------------- 3
rule("3 比多少对：C(n,2) 减同车对")
for tag, q in [("两窗", gap("T1 占用 [0,5)", "T2 占用 [20,25)")),
               ("三窗", gap("T1 占用 [0,5)", "T2 占用 [20,25)", "T3 占用 [40,45)")),
               ("三窗含同车", gap("T1 占用 [0,5)", "T1 占用 [20,25)", "T2 占用 [40,45)"))]:
    r = check_text(q)
    print(f"  {tag:<10} compared={r.proof['compared']} ｜ {r.status}")

# ---------------------------------------------------------------- 4
rule("4 嵌套布局从前会漏，现在全比")
NEST = gap("T1 占用 [0,30)", "T2 占用 [5,10)", "T3 占用 [25,28)")
r = show("嵌套", NEST)
print(f"  违规对：{[tuple(v[:2]) for v in r.proof['violations']]}")

# ---------------------------------------------------------------- 5
rule("5 同车两段重叠：不再说「均满足」")
OK_ELSEWHERE = gap("T1 占用 [0,20)", "T1 占用 [10,15)", "T2 占用 [40,50)")
r = show("同车重叠 + 跨车都够", OK_ELSEWHERE)
print(f"  要补：{[(s['slot'], s['target']) for s in r.missing]}")

# ---------------------------------------------------------------- 6
rule("6 同车重叠 + 跨车真违规：证伪照旧，多一条说明")
r = check_text(MISSED)
print(f"  {r.status} ｜ 码 {r.codes}")
print(f"  违规对：{[tuple(v[:2]) for v in r.proof['violations']]}")
print("  注：同车重复只加一条说明，不影响「跨车确实超了」这个结论")

# ---------------------------------------------------------------- 7
rule("7 库路径同构")


def store(*texts):
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


for tag, facts in [
    ("同车重叠+跨车够", ("Occupancy(T1, Section_BC, 0, 20)", "Occupancy(T1, Section_BC, 10, 15)",
                  "Occupancy(T2, Section_BC, 40, 50)")),
    ("同车重叠+跨车违规", ("Occupancy(T1, Section_BC, 0, 20)", "Occupancy(T1, Section_BC, 10, 15)",
                    "Occupancy(T2, Section_BC, 21, 30)")),
    ("正常", ("Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 20, 30)")),
]:
    r = check_gap_kb(store(*facts), section="Section_BC", min_gap=3)
    print(f"  {tag:<16} → {r.status:<16} compared={r.proof['compared']} 码={r.codes}")

# ---------------------------------------------------------------- 8
rule("8 能说 / 不能说")
for line in [
    "能说：间隔比较改为全部跨车段对，同车多段不再把跨车对挤出比较范围",
    "能说：同车两段重叠时，间隔结论不再报「均满足」，改判数据矛盾并要求改正",
    "能说：说明里的「N 对」现在等于实际比较的对数（以前是窗数减一）",
    "不能说：间隔检查已完整（只修了「相邻链断裂」这一种漏判）",
    "不能说：两条路的间隔结论一致了（窗来源仍不同：库 vs 题面）",
    "不能说：包络语义已实现（没做按车合并，仍按段比）",
]:
    print(f"  · {line}")
