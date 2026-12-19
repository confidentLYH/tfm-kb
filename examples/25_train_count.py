"""N47 / D-60：题面说了几列车，系统要听见；证据是不对称的。

旧版对所有题都用同一把尺子：只要手上有两条窗就判。
于是「已知共 3 列车，只给了 2 条不重叠的窗」被答成「满足」——
第 3 列车完全可能插在空档里，那句话是把「没看见」当成了「不存在」。

本单元把证据分成两个方向：**证伪可以只用一部分，证成必须看全。**

跑：python examples/25_train_count.py
"""

from tfm.explain import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json
from tfm.llm.dialog import ClarifySession
from tfm.tsrl import parse


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def show(tag, q, st=None):
    p = ask_json(q, store=st) if st else ask_json(q)
    print(f"{tag}")
    print(f"  {q}")
    print(f"  动作 {p['action']} ｜ 结论 {p['verdict']} ｜ 码 {p['codes']}")
    for s in p["clarify"] or ():
        print(f"  要问：{s['ask']}")
    for c in p["caveats"]:
        if "未判定" in c or "未知" in c or "尚未作答" in c:
            continue
        print(f"  · {c}")


# ================================================================ ① 读得懂几列车
rule("① 「共 3 列车」这类话，现在能读数了")

from tfm.check.core import _train_count  # noqa: E402

for text in ("本区段共 3 列车", "共三列车", "共两趟车", "只有这一列车", "共有若干列车"):
    print(f"  {text:<12} → {_train_count(text)}")


# ================================================================ ② 证成必须看全
rule("② 证成：说共 3 列车，只给 2 条不重叠的窗 → 不判，要第 3 条")
show("间隔题", "B—C 区段最小间隔 3，本区段共 3 列车，"
              "T1 占用 [0,5)，T2 占用 [10,12)，是否满足？")
print("  改前这里答 ENTAILED（峰值 1、比较 1 对、余量 2）——第 3 列车插在 5–10 之间就破了。")


# ================================================================ ③ 证伪可以看部分
rule("③ 证伪：同样缺 1 条窗，但已见的两条已经超了 → 结论成立")
show("容量题", "B—C 区段容量为 1，本区段共 3 列车，"
              "T1 占用 [0,5)，T2 占用 [3,8)，是否超容量？")
print("  峰值 2 > 容量 1 已经成立，第 3 列车来不来都不会把它救回来。")


# ================================================================ ④ 零窗 + 已知总数
rule("④ 一条窗都没有，但知道有几列车 → 要一条，并说清已知几列")
show("零窗", "B—C 区段容量为 1，本区段共 3 列车，是否超容量？")
print("  改前：clarify 但槽位是空的（正文说要信息，结构化字段什么都没有）。")


# ================================================================ ⑤ 多轮：报数 / 补窗
rule("⑤ 多轮里，报总数和补一条窗都受理")

Q = "B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？"

s = ClarifySession(Q)
s.ask()
p = s.supply("共 3 列车")
print(f"  答「共 3 列车」→ {p['action']} ｜ {p['clarify'][0]['ask']}")

s = ClarifySession(Q)
s.ask()
p = s.supply("T2 占用 [5,10)")
print(f"  答「T2 占用 [5,10)」→ {p['verdict']} ｜ 码 {p['codes']}")
print("  这条最该修：`need_window` 的提示原文就是「例如「T2 占用 [5,10)」」，")
print("  旧版照着写会被自己拒收。")


# ================================================================ ⑥ 库路径
rule("⑥ 库路径：库里登记不全时，要说清这是改库的事")

KB = store("Occupancy(T1, Section_BC, 10, 20)",
           "Occupancy(T2, Section_BC, 11, 13)",
           "HasSectionCapacity(Section_BC, 2)")

show("库 2 窗 / 题面 3 列 / 容量 2", "BC 区段容量为 2，本区段共 3 列车，是否超容量？", KB)
show("库 2 窗 / 题面 3 列 / 容量 1", "BC 区段容量为 1，本区段共 3 列车，是否超容量？", KB)
show("题面不报数（基线不变）", "BC 区段容量为 2，是否超容量？", KB)


# ================================================================ ⑦ 边界
rule("⑦ 边界：这些它听不懂")
for q in ("本区段共有若干列车，T1 占用 [0,5)，容量为 1，是否超容量？",
          "本区段共 0 列车，T1 占用 [0,5)，容量为 1，是否超容量？"):
    p = ask_json(q)
    print(f"  {q[:30]}…\n    → {p['action']} ｜ 槽位 {[s['slot'] for s in p['clarify'] or ()]}")
print("  「若干」不认识；「共 0 列车」与「有一条窗」自相矛盾，本层不查这种矛盾（见限制）。")


# ================================================================ ⑧ 不能说的话
rule("⑧ 不能说的话")
for line in (
    "不能说「窗数不全的问题解决了」——只在题面明说列车数时成立。",
    "不能说「系统知道有几列车」——它只知道用户说有几列车。",
    "不能说「间隔/容量结论因此更准了」——只堵住了「缺窗也答满足」这一个口子。",
    "不能说「提示与受理已经不矛盾了」——只补了 other_trains 这一格。",
    "不能说「中文数字支持了」——只有 1–10，且只在列车数上。",
):
    print("  -", line)
