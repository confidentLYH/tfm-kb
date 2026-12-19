"""N53 / D-68：模糊阈值不能当硬阈值。

同一个人话里，间隔阈值有三种写法，待遇必须不同：

    `最小间隔约 3`        → 拒判：按低一档判违规、按高一档判合规，结论会翻
    `间隔 3 分钟左右`      → 拒判（同上）——以前被**静默当成 3** 去证伪，这是最危险的一种
    `最小间隔 3 以上`      → 正常判：语义就是 ≥3，可以当硬阈值

还有两处不能误伤：`约束` 里也有「约」；`左右两侧` 里也有「左右」。

跑：python examples/31_vague_threshold.py
"""

from tfm.check.core import check_text
from tfm.check.kb import check_gap_kb
from tfm.explain import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def gap(head):
    return f"B—C 区段{head}。T1 占用 [0,10)，T2 占用 [12,20)，是否满足？"


def store(*texts):
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ---------------------------------------------------------------- 1
rule("1 三种写法，三种待遇")
print(f"  {'写法':<22}{'判定':<17}{'取到的阈值'}")
print(f"  {'-' * 22}{'-' * 17}{'-' * 12}")
for head in ("最小间隔 3", "最小间隔 3 以上", "最小间隔 3 左右", "最小间隔约 3"):
    r = check_text(gap(head))
    print(f"  {head:<22}{r.status:<17}{r.proof.get('min_gap')}")

print("\n  前两种当硬阈值算；后两种一律不答——不是懒，是答了会翻：")
print("  真实间隔 2：按 3 判「违规」，按 4 判「合规」")

# ---------------------------------------------------------------- 2
rule("2 前置模糊：以前说「你没给」，其实你给了")
q = gap("最小间隔约 3")
r = check_text(q)
print(f"  {q}")
print(f"  → {r.status} ｜ {r.codes}")
print(f"  → {r.note}")
print("\n  改之前：NOT_APPLICABLE「题面未给间隔值，无法比较」——归因错")

# ---------------------------------------------------------------- 3
rule("3 后置模糊：以前静默当成 3，会加强结论")
q = gap("间隔 3 分钟左右")
r = check_text(q)
print(f"  {q}")
print(f"  → {r.status} ｜ min_gap={r.proof.get('min_gap')}")
print(f"  → {r.note}")
print("\n  改之前：REFUTED「1 对跨车占用间隔不足 3」——把「约」当硬约束，把「可能」说成「确定」")

# ---------------------------------------------------------------- 4
rule("4 区间：不是一个数")
for head in ("最小间隔 3 到 5 分钟", "最小间隔 3~5"):
    r = check_text(gap(head))
    print(f"  {head:<20}{r.status:<16}{r.note}")

# ---------------------------------------------------------------- 5
rule("5 不误伤：模糊词不在阈值旁边就不算")
case = ("B—C 区段受约束的最小间隔 3。T1 占用 [0,10)，T2 占用 [12,20)，是否满足？",
        "B—C 区段左右两侧最小间隔 3。T1 占用 [0,10)，T2 占用 [12,20)，是否满足？",
        "B—C 区段最小间隔 3。T1 占用 [0,10) 左右，T2 占用 [12,20)，是否满足？")
for q in case:
    r = check_text(q)
    print(f"  {r.status:<16} min_gap={r.proof.get('min_gap')}  {q[:26]}…")
print("\n  「约束」含「约」、「左右两侧」含「左右」，都靠「紧邻阈值」排除")

# ---------------------------------------------------------------- 6
rule("6 澄清要问「确切值」，不是再问一遍有没有")
print(answer(gap("最小间隔约 3")).text)

# ---------------------------------------------------------------- 7
rule("7 库路径不受影响：库里的阈值是结构化事实，没有模棱两可")
s = store("HasMinHeadway(Section_BC, 3)",
          "Occupancy(T1, Section_BC, 0, 10)",
          "Occupancy(T2, Section_BC, 12, 20)")
r = check_gap_kb(s, section="Section_BC")
print(f"  HasMinHeadway(Section_BC, 3) → {r.status} ｜ {r.note}")

print("\n[OK] 31_vague_threshold")
