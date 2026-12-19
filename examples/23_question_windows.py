"""N45 / D-58：题面写了占用窗，就以题面为准。

N14 的规则是「库里有窗就以库为准」。那条规则在**题面没写窗**时是对的：库里的
`Occupancy/4` 是登记记录，比随口一句可信。但它有一个后果没被考虑——

    用户写了两段不重叠的窗问「超不超」，系统按库里的重叠窗答「超」，一句话也不说。

答的不是他问的那题。本单元把权威顺序反过来：题面写了窗就按题面算，库里写法不同
必须说出来（`kb_disagrees`）。

跑：python examples/23_question_windows.py
"""

from tfm.knowledge.facts import Fact, FactStore
from tfm.explain import answer
from tfm.llm.contract import caveats_of
from tfm.tsrl import parse


def store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# 库里：T1 10–20、T2 12–16，交叠，峰值 2；容量 1 → 会判超容量
KB_OVERLAP = ("Occupancy(T1, Section_BC, 10, 20)",
              "Occupancy(T2, Section_BC, 12, 16)",
              "HasSectionCapacity(Section_BC, 1)")


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def show(tag, q, kb=None):
    a = answer(q, store=kb) if kb else answer(q)
    src = (a.detail or {}).get("proof", {}).get("occupancy_source", "-")
    print(f"{tag}\n  结论 {a.verdict} ｜ 码 {list(a.codes)} ｜ 占用窗来源 {src}")
    print(f"  {a.text.splitlines()[1] if len(a.text.splitlines()) > 1 else a.text}")
    return a


def main():
    Q = "T1 占用 [0,5)，T2 占用 [5,10)，B—C 区段容量为 1，是否超容量？"

    rule("① 同一句话：修复前按库答 CONFLICT，修复后按题面答 ENTAILED")
    show("无库 ", Q)
    show("有库 ", Q, store(*KB_OVERLAP))
    print("  修复前（N14）：有库那条答 CONFLICT（库峰值 2 > 容量 1），"
          "且一个字都没提「你写的窗我没用」。")
    print("  修复后：按题面峰值 1 答 ENTAILED，并把库里的窗念出来（下一节）。")

    rule("② 现在：按题面算，并把库里的写法念出来")
    a = show("有库 ", Q, store(*KB_OVERLAP))
    print(f"  库里记的是：{(a.detail or {}).get('proof', {}).get('kb_windows')}")
    print("  提醒：" + "；".join(caveats_of(a)))

    rule("③ 写法一致就不出声（别制造狼来了）")
    show("一致 ", "T1 占用 [10,20)，T2 占用 [12,16)，B—C 区段容量为 2，是否超容量？",
         store(*KB_OVERLAP))

    rule("④ 题面不给窗，库照旧说了算（N14 不变）")
    show("无窗 ", "B—C 区段容量为 1，是否超容量？", store(*KB_OVERLAP))

    rule("⑤ 题面窗带开闭，这一点库窗永远给不了")
    half = show("半开 ", "T1 占用 [0,5)，T2 占用 [5,10)，B—C 区段容量为 1，是否超容量？",
                store(*KB_OVERLAP))
    closed = show("都闭 ", "T1 占用 [0,5]，T2 占用 [5,10]，B—C 区段容量为 1，是否超容量？",
                  store(*KB_OVERLAP))
    print(f"  半开峰值 1（{half.verdict}）→ 都闭峰值 2（{closed.verdict}）："
          f"差别就在 5 这个时刻两车在不在场。库里的 Occupancy/4 没有开闭字段。")

    rule("⑥ 间隔路径同理")
    kb_gap = store("Occupancy(T1, Section_BC, 10, 15)",
                   "Occupancy(T2, Section_BC, 15, 20)",
                   "HasMinHeadway(Section_BC, 2)")
    show("按题面", "B—C 区段最小间隔为 2。T1 占用 [0,10)，T2 占用 [15,25)，是否满足？", kb_gap)
    print("  库里两段贴在一起（间隔 0），按库会判不满足；题面写的间隔 5，按题面判满足。")

    rule("⑦ 题面窗 + 某时刻：本层不做，宁可拒判")
    a = answer("T1 占用 [0,5)，T2 占用 [5,10)，B—C 区段容量为 1，15 时是否超容量？",
               store=store(*KB_OVERLAP))
    print(f"  结论 {a.verdict} ｜ 动作 {a.action} ｜ 码 {list(a.codes)}")
    print(f"  {a.text.splitlines()[0]}")
    print("  不能悄悄把「15 时」丢掉再答峰值——那是替用户改了问题。")

    rule("⑧ 不能说的话")
    for line in [
        "不是「库不再覆盖题面」——只在「容量/间隔 + 题面有窗」这一条路上成立。",
        "不是「用户写错会被纠正」——只把库里的写法念出来，不改用库。",
        "不是「开闭差异也会提示」——比写法只看车名与起止，不看 []。",
        "不是「多车场景已支持」——题面有窗时库里的其他车不参与。",
        "不是「两路余量一致了」——题面优先之后，两条路算的本来就是不同数据。",
    ]:
        print(" ·", line)


if __name__ == "__main__":
    main()
