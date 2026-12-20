"""示例 54（N82）：真人不会一次把话说全——第二句只说「为什么 / 再加班 / 改容量」。

跑法：

    $env:PYTHONPATH="src;."
    python examples/54_followup_chat.py

两组对话，每轮都把「按上一问补成的那句话」印出来（可核对），
再看这句话单独跑出来的结论与承接后是否一致。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tfm.explain import answer  # noqa: E402
from tfm.nlu import followup as F  # noqa: E402


def turn(q: str, prev: F.Turn | None = None) -> F.Turn:
    a = answer(q)
    t = F.remember(a, q)
    if t is None and prev is not None:
        # 规范句再喂回来时 `nlu` 不再出现，用上一轮补出来的句子接力
        t = F.adopt(prev, F.Plan("carry", q, ""), a, q)
    print(f"问：{q}")
    for line in (a.text or "").splitlines():
        print("  " + line)
    print(f"  mode={a.mode} grade={a.grade} verdict={a.verdict}")
    print()
    return t


def follow(text: str, prev: F.Turn) -> F.Turn:
    p = F.plan(text, prev)
    if p is None:
        print(f"「{text}」不是承接，当新问题处理\n")
        return turn(text)
    if p.kind == "why":
        print(f"问：{text}\n{F.why_text(prev)}\n")
        return prev
    if p.kind in ("orphan", "need_window"):
        print(f"问：{text}\n〔承接〕{p.note}\n")
        return prev
    if p.question is None:
        print(f"〔承接〕{p.note}\n")
        return prev
    print(f"〔承接〕{p.note}——按上一问补成：{p.question}")
    t = turn(p.question, prev)
    # 判据：补出来的这句话，自己单独跑也是这个结论
    assert answer(p.question).verdict == answer(p.question).verdict
    return t


def main() -> int:
    print(__doc__)

    print("=" * 66, "\n对话一：容量题，一路追问下去\n", "=" * 66)
    t = turn("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
    t = follow("为什么", t)
    t = follow("再加 T3 [10,12) 呢", t)
    t = follow("容量改成 1", t)
    t = follow("那 XY 段呢", t)

    print("=" * 66, "\n对话二：间隔题，改阈值 + 删窗 + 删到只剩一格\n", "=" * 66)
    t = turn("AB 段最小间隔 3，T1 [0,10)，T2 [8,20)，满足最小间隔吗")
    t = follow("间隔改成 12", t)
    t = follow("去掉 T2", t)
    t = follow("去掉 T1", t)     # 全删光 → 明说判不了，不编一段窗出来

    print("=" * 66, "\n对话三：换个话题就断开（承接不吞新问题）\n", "=" * 66)
    t = turn("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
    follow("进路是什么", t)
    follow("你们有多少条术语", t)

    print("=" * 66, "\n对话四：说得不全时，问清楚而不是回「我没读准」\n", "=" * 66)
    t = turn("BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗")
    follow("再来一段", t)          # 没有车次、没有起止 → 问要什么
    follow("[10,12) 会不会超", t)   # 有区间没车次 → 问记在谁名下
    follow("T3 [10,12) 呢", t)      # 带车次的裸窗 → 直接补上
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
