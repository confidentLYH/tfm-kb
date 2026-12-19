"""N55 / D-70：两条路径共用同一个阈值正则。

N54 修了「阈值说不清却被拿去算」，但留下一条更隐蔽的分裂——两边各写一条正则：

    answer.py  `_GAP_RE   = 间隔\\s*(\\d+)`                    ← 只认「间隔 3」
    core       `GAP_VALUE_RE = 间隔\\s*(?:为|是|…)?\\s*(?:不少于|…)?\\s*(\\d+)`

「最小间隔不少于 3」在题面写窗时能判，靠库时却说「题面未给间隔值」——用户给了。

跑：python examples/33_shared_threshold.py
"""

import re

from tfm.check.core import CAP_VALUE_RE, GAP_VALUE_RE
from tfm.explain import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json
from tfm.tsrl import parse

#: 修前 answer.py 用的窄正则（保留原文，用来演示差异）
OLD_GAP_RE = re.compile(r"间隔\s*(\d+(?:\.\d+)?)")


def rule(title):
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def store(*texts):
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


SHORT = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 22, 30)")
EDGE = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 23, 30)")

# ---------------------------------------------------------------- 1
rule("1 同一句话，两条正则各看到什么")
heads = ["最小间隔 3", "最小间隔为 3", "最小间隔是 3 分钟", "最小间隔不少于 3", "最小间隔约 3"]
print(f"  {'题面写法':<22}{'旧 _GAP_RE':<14}{'GAP_VALUE_RE'}")
print(f"  {'-' * 22}{'-' * 14}{'-' * 14}")
for h in heads:
    a = OLD_GAP_RE.search(h)
    b = GAP_VALUE_RE.search(h)
    print(f"  {h:<22}{str(a.group(1) if a else '—'):<14}{b.group(1) if b else '—'}")
print("\n  旧正则少认三种写法。少认的后果不是「报错」，是「说你没给」。")

# ---------------------------------------------------------------- 2
rule("2 修前：题面写窗能判，靠库说「没给」")
q_text = "B—C 区段最小间隔不少于 3。T1 占用 [10,20)，T2 占用 [22,30)，是否满足？"
r1 = answer(q_text)
print(f"  题面写窗 → {r1.verdict}（{r1.action}）")
print("  靠库     → 修前走 _GAP_RE：匹配不上「不少于」→ 库里没值 → unbound")
print("             「题面未给间隔值」——用户明明给了")

# ---------------------------------------------------------------- 3
rule("3 修后：两条路同结论")
for h in ["最小间隔不少于 3", "最小间隔是 3 分钟"]:
    text = f"B—C 区段{h}。T1 占用 [10,20)，T2 占用 [22,30)，是否满足？"
    kb = f"BC 区段{h}，是否满足？"
    v1 = answer(text).verdict
    p = ask_json(kb, store=store(*SHORT))
    print(f"  {h:<18}文本路径 {str(v1):<10}库路径 {str(p['verdict']):<10}{p['codes']}")

# ---------------------------------------------------------------- 4
rule("4 模糊词表剩下的两个：两条路都拒判")
for h, facts, why in (("最小间隔将近 3", SHORT, "不到 3"),
                      ("最小间隔 3 余分钟", EDGE, "略大于 3")):
    p = ask_json(f"BC 区段{h}，是否满足？", store=store(*facts))
    print(f"  {h:<20}{why:<10}{p['verdict']:<17}{p['codes']}")

# ---------------------------------------------------------------- 5
rule("5 别误伤：准确值和明确下界照判")
for h, facts in (("最小间隔 3", SHORT), ("最小间隔不少于 3", EDGE),
                 ("最小间隔 3 以上", SHORT)):
    p = ask_json(f"BC 区段{h}，是否满足？", store=store(*facts))
    print(f"  {h:<20}{p['verdict']:<10}{p['codes']}")

# ---------------------------------------------------------------- 6
rule("6 容量侧用的是同一条规则")
TWO = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)")
for q in ("BC 区段容量＝2，是否超容量？", "BC 区段容量为 1，是否超容量？",
          "BC 区段容量 1 左右，是否超容量？"):
    p = ask_json(q, store=store(*TWO))
    print(f"  {q:<26}{str(p['verdict']):<17}{p['codes']}")
print(f"\n  CAP_VALUE_RE 认「＝2」这种写法：{bool(CAP_VALUE_RE.search('容量＝2'))}")

print("\n[OK] N55：两条路径共用 GAP_VALUE_RE / CAP_VALUE_RE，模糊词表补到 6 个词有题")
