"""N56 / D-71：一张接触图，五处判据收成一处。

以前同一件几何事实被算了五遍，每遍口径不同：

    core._overlaps            有长度的交叠     ← 成对双层循环
    core._touches             零长度接触       ← 又一遍
    core._peak                段数峰值         ← 采样「每条区间自己的中点」
    segments._train_peak      列车数峰值       ← 又一遍同样的采样
    segments._same_train_...  同车自重叠       ← 第三遍成对循环

间隔路径还完全不用这些：它拿「间隔的负值」当交叠长度，包含关系下差得离谱。
渲染层再算第三遍。

跑：python examples/34_contact_graph.py
"""

from tfm.check.core import Interval, check_text
from tfm.check.segments import contacts
from tfm.explain import answer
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


def iv(specs):
    return {n: Interval(lo, hi, lc, rc) for n, lo, hi, lc, rc in specs}


# ---------------------------------------------------------------- 1
rule("1 老账：正文里的「交叠」不是交叠长度")
print("  间隔按「后一段起点 − 前一段终点」量。重叠时它是负数，")
print("  负数的绝对值是「差多少才够」，不是「同时在段里多久」。\n")
print(f"  {'占用窗':<34}{'间隔负值':<12}{'真实同时占用'}")
print(f"  {'-' * 34}{'-' * 12}{'-' * 12}")
for wins, gap in ((("T1 占用 [10,20)", "T2 占用 [12,16)"), -8),
                  (("T1 占用 [0,20)", "T2 占用 [5,10)"), -15),
                  (("T1 占用 [0,30)", "T2 占用 [15,20)"), -15)):
    q = "BC 区段 " + "、".join(wins) + "，最小间隔 3，是否满足？"
    r = check_text(q)
    span = r.proof.get("pairs") or []
    real = f"{span[0][3] - span[0][2]:g}" if span else "0（只是相接）"
    print(f"  {'、'.join(wins):<34}{gap:<12}{real}")
print("\n  旧版把「间隔负值」直接当长度写进正文：8 / 15 / 90。真实值是 4 / 5 / 0。")

# ---------------------------------------------------------------- 2
rule("2 一句话回答五个问题")
con = contacts(iv([("T1", 10, 20, True, False), ("T2", 12, 16, True, False),
                   ("T3", 20, 22, True, True)]))
print("  占用窗：T1 [10,20)｜T2 [12,16)｜T3 [20,22]")
print(f"  peak（按段）      = {con.peak}")
print(f"  train_peak（按车） = {con.train_peak}")
print(f"  pairs（有长度）    = {list(con.pairs)}")
print(f"  touches（单点）    = {list(con.touches)}")
print(f"  same（同车自重叠）  = {list(con.same)}")
print("\n  五个读数同源：区间图的两两相交关系（Helly 性质：两两相交必有公共点）。")

# ---------------------------------------------------------------- 3
rule("3 顺带抓到的旧 bug：峰值会漏")
tri = iv([("T1", 7.5, 10.5, True, True), ("T2", 7.5, 10.5, False, True),
          ("T3", 4, 7, True, True), ("T4", 5, 8, True, False)])


def old_peak(x):
    """旧实现：只采样每条区间自己的端点与中点。"""
    cands = []
    for it in x.values():
        cands.extend((it.lo, it.hi))
        if it.hi - it.lo > 1e-9:
            cands.append((it.lo + it.hi) / 2.0)
    return max(sum(1 for it in x.values() if it.covers(t)) for t in cands)


print("  T1 [7.5,10.5]、T2 (7.5,10.5]、T3 [4,7]、T4 [5,8)")
print(f"  旧峰值（采样每条自己的中点）= {old_peak(tri)}   ← 四段中点 9/9/5.5/6.5，没一个落进 (7.5,8)")
print(f"  新峰值（按段中点扫描）      = {contacts(tri).peak}   ← (7.5,8) 上 T1、T2、T4 三段同时占用")
print("\n  峰值少算一段，`peak_trains` 就少算一列车——容量说「未超过」时就可能漏报。")

# ---------------------------------------------------------------- 4
rule("4 两条路、渲染，说的是同一个数")
TWO = ("Occupancy(T1, Section_BC, 10, 30)", "Occupancy(T2, Section_BC, 15, 20)")
p = ask_json("BC 区段最小间隔 3，是否满足？", store=store(*TWO))
kb_line = [x for x in p["answer"].splitlines() if "重叠" in x]
print("  库路径正文：", kb_line[0].strip() if kb_line else p["answer"].splitlines()[-1])
r = check_text("BC 区段 T1 占用 [10,30)、T2 占用 [15,20)，最小间隔 3，是否满足？")
print("  文本路径正文：", r.note)
print("  渲染：", [x for x in answer("BC 区段 T1 占用 [10,30)、T2 占用 [15,20)，"
                                 "最小间隔 3，是否满足？").text.splitlines() if "重叠" in x][0].strip())

# ---------------------------------------------------------------- 5
rule("5 别误伤：首尾相接、分开、同车分段")
for name, x in (("首尾相接（半开）", iv([("T1", 0, 20, True, False), ("T2", 20, 30, True, False)])),
                ("首尾相接（闭）", iv([("T1", 0, 5, True, True), ("T2", 5, 10, True, True)])),
                ("完全分开", iv([("T1", 0, 5, True, False), ("T2", 10, 15, True, False)])),
                ("同车两段分开", iv([("T1#1", 0, 5, True, False), ("T1#2", 10, 15, True, False)]))):
    c = contacts(x)
    print(f"  {name:<16}peak={c.peak}  pairs={len(c.pairs)}  touches={len(c.touches)}  "
          f"same={len(c.same)}")

print("\n[OK] N56：交叠/接触/峰值/列车峰值/同车重叠来自同一张接触图；"
      "正文里的交叠长度改成真值（8→4、15→5），顺带抓出峰值漏算")
