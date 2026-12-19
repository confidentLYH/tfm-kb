"""N74 / D-89：先分清「这是哪一类问题」，再决定怎么答。

跑：python examples/50_ask_modes.py

看四件事：

1. 「交通是什么」不再回「这句我没读准」——它回一句定义，并标明**这是本系统的定义，不是标准条文**；
2. 条款里的术语（列车 / 车站 / 道岔）回**原句 + 条款号 + 行号**，等级 A；
3. 没收录的（铝锅、客流）说「没收录」，并给出可替代的问法——等级 D，不装懂；
4. 带数字的判定题**不进释义**，仍走判定：口径、证据、结论一项不少。
"""

from tfm.explain import answer
from tfm.llm.contract import ask_json
from tfm.modes import terms


def rule(title):
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def show(q, limit=8):
    a = answer(q)
    print(f"\n问：{q}")
    print(f"   {a.action} / route={a.route} / mode={a.mode} / grade={a.grade} / verdict={a.verdict}")
    for line in a.text.splitlines()[:limit]:
        print("   " + line)
    return a


def main():
    rule("① 截图里那句话：现在有专门的出口")
    show("交通是什么")

    rule("② 条款里的术语：回原句 + 出处（A 级 = 可核对）")
    show("什么是列车")
    show("道岔")

    rule("③ 本系统自己的口径：标明「不是标准条文」（P 级）")
    show("容量是什么")
    show("占用窗")

    rule("④ 两个容易混的量：只给各自定义 + 一句已核对过的辨析")
    show("容量和列车容量有什么区别")

    rule("⑤ 没收录就说没收录（D 级），并给出可替代的路")
    show("不粘锅是什么", limit=6)

    rule("⑥ 判定题不许被释义抢走")
    a = show("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗", limit=6)
    assert a.mode is None and a.verdict == "ENTAILED"

    rule("⑦ 给程序看：契约里多了 mode / grade")
    p = ask_json("列车是什么")
    print(f"  schema={p['schema_version']}  mode={p['mode']}  grade={p['grade']}")
    print(f"  source={p['check'].get('source')}")
    print(f"  caveats={p['caveats']}")

    rule("⑧ 术语表里到底有什么")
    items = terms.load()
    clause = [t for t in items if t.authoritative]
    print(f"  共 {len(items)} 条：{len(clause)} 条取自 ITS 0293.1，{len(items) - len(clause)} 条是本系统定义")
    print("  条款术语：" + "、".join(t.term for t in clause[:12]) + " …")
    print("  项目定义：" + "、".join(t.term for t in items if not t.authoritative))

    rule("⑨ 这一格能说 / 不能说")
    for line in [
        "能说：这个术语在本库里的定义、出处、以及它在判定里怎么用。",
        "不能说：本库没收录的概念（说「没收录」，不说「不存在」）。",
        "不能说：把项目定义当成标准条文——P 级就是 P 级，正文里明写。",
        "不能说：释义模式会「理解」同义概念——它查表，查不到就说查不到。",
    ]:
        print(" ·", line)


if __name__ == "__main__":
    main()
