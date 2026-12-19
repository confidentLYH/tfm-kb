"""N73 / D-88：同一件事的十种说法。

跑：python examples/49_paraphrase.py

看三件事：

1. 同一道题换说法，结论不变（这层是"归一"，不是"猜"）；
2. 归一之后，正文会念出它换成了哪一句（不许偷偷换）；
3. 四类**故意不归一**的说法：模糊阈值、方向口径、带时刻、坏窗——它们各有各的失败方式。
"""

from tfm.explain import answer
from tfm.llm.contract import ask_json
from tfm.nlu import read


def rule(title):
    print(f"\n{'=' * 68}\n{title}\n{'=' * 68}")


def show(tag, q, **kw):
    a = answer(q, **kw)
    print(f"\n[{tag}] {q}")
    print(f"   {a.action} / {a.verdict} / {list(a.codes)}")
    print("   " + a.text.splitlines()[0])
    return a


def main():
    rule("① 同一个问题，六种说法，六个一样的结论")

    same = [
        "B—C 区段容量为 2。T1 占用 [0,8)，T2 占用 [6,10)。是否超容量？",
        "BC 区段容量 2，T1 [0,8)，T2 [6,10)，超容量吗",
        "B到C这一段最多能放 2 列，T1 [0,8)、T2 [6,10) 都在，会不会挤",
        "闭塞分区 BC 的通过能力是 2 列，T1 [0,8)，T2 [6,10)，够不够用",
        "上限 2 列的 B—C 段，T1 [0,8) 和 T2 [6,10) 全在，装得下吗",
        "站间 B—C 通行能力 2，T1 [0,6)、T2 [4,9)，够用吗",
    ]
    for i, q in enumerate(same, 1):
        show(f"{i}", q)
    print("\n  前五句是同一组数据（峰值 2、容量 2 → 不超）；"
          "第六句换了数据（峰值 2、容量 2 → 也不超），用来证明不是背答案。")

    rule("② 归一是「改写」而不是「理解」：正文会念出换成了哪一句")
    a = show("口语", "BC 段限速 80，T1 跑 90，超速了吗")
    print("   trace：" + " → ".join(a.trace))

    rule("③ 读得出在问什么、但槽位不全 → 问具体那一格")
    show("缺两个", "B到C这一段最多能放几列车？现在T1、T2都在上面，会不会挤？")

    rule("④ 读不出是哪一类 → 说清范围，不套默认口径")
    show("范围外", "这趟车会不会晚点")

    rule("⑤ 四类故意不归一（各自的失败方式都很贵）")
    for tag, q in [
        ("模糊阈值", "BC 区段容量 1 左右，是否超容量？"),
        ("方向口径", "BC 区段容量 2，按方向计，不按方向计，是否超容量？"),
        ("带时刻  ", "T1 占用 [0,5)，T2 占用 [5,10)，B—C 区段容量为 1，15 时是否超容量？"),
        ("坏窗    ", "T1 占用 [20,10)，B—C 区段容量为 1，是否超容量？"),
    ]:
        rd = read(q)
        why = ("vague" if rd.vague else "direction" if rd.direction_sensitive
               else "time" if rd.has_time else "broken_window" if rd.broken_window
               else "无")
        print(f"  {tag}  usable={rd.usable}  原因={why}")
    print("  这四种都不改写：改写会把「约 3」拍成 3、把口径矛盾抹成能判、"
          "把「那一刻」偷换成「峰值」、把「窗写坏了」说成「没有窗」。")

    rule("⑥ 契约里带出归一证据（给上游程序用）")
    payload = ask_json("BC 段限速 80，T1 跑 90，超速了吗")
    nlu = payload["check"]["nlu"]
    print(f"  kind={nlu['kind']}  speed={nlu['speed']}  limit={nlu['limit']}")
    print(f"  canonical={nlu['canonical']}")
    print(f"  caveat={[c for c in payload['caveats'] if '归一' in c]}")

    rule("⑦ 不能说的话")
    for line in [
        "不是「能听懂人话」——只认三类题（容量/间隔/超速）与一张词表，词表外仍是读不出。",
        "不是「说得越多越好」——方向口径、模糊阈值、带时刻、坏窗一律不改写。",
        "不是「归一层自己判」——判定仍走原管线，归一层只交回一句规范句。",
        "不是「题库变好了」——116 题的结论与指标一个字没变，这是硬约束。",
    ]:
        print(" ·", line)


if __name__ == "__main__":
    main()
