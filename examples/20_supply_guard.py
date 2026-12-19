"""N43 示例：补进来的话要先被听懂。

    $env:PYTHONPATH="src;."; python examples/20_supply_guard.py

三块：
1. 抽数——「2026 年大概是 1 列」里的量是 1，不是 2026；
2. 域校验——容量不能是 0、负数、小数，拒收要说清理由；
3. 拒收之后还能重答同一格。

第 1 块会把噪声表临时清空一次，好让读者看到**修复前的样子**：
同一句话会被听成容量 2026，于是「超容量」被判成「容量够用」——结论方向被带反。
"""

from __future__ import annotations

import tfm.llm.dialog as dialog
from tfm.bench.verifiable import TWO, _facts
from tfm.llm.dialog import ClarifySession, SupplyRejected, _sentence

CAP_Q = "BC 区段容量上限若干，是否超容量？"


def one(raw: str, listener: str = "新") -> str:
    s = ClarifySession(CAP_Q, store=_facts(TWO))
    s.ask()
    try:
        out = s.supply(raw)
        return f"{listener}听成「{s.question.splitlines()[-1]}」→ {out['verdict']}"
    except SupplyRejected as exc:
        return f"{listener}拒收（{exc.reason}）：{exc.hint}"


def main() -> int:
    print("---- 一、抽数：数字不都是量 ----\n")
    for raw in ["1", "2026 年大概是 1 列", "第 3 号方案里是 1 列", "3 号线说是 1 列"]:
        print(f"  补「{raw}」→ {one(raw)}")

    print("\n  把噪声表临时清空，复现修复前的抽取：")
    saved = dialog._NOISE
    dialog._NOISE = ()
    try:
        print(f"  补「2026 年大概是 1 列」→ {one('2026 年大概是 1 列', '旧行为')}")
        print("  ↑ 容量被听成 2026，占用 2 列 → 说「够用」。真意 1 列 → 「超容量」。方向反了。")
    finally:
        dialog._NOISE = saved

    print("\n---- 二、域校验：不合格就拒收，不硬凑 ----\n")
    for raw in ["0", "-1", "0.5", "两列"]:
        s = ClarifySession(CAP_Q, store=_facts(TWO))
        s.ask()
        try:
            s.supply(raw)
            print(f"  补「{raw}」→ 受理")
        except SupplyRejected as exc:
            print(f"  补「{raw}」→ 拒收 {exc.reason}：{exc.hint}")

    print("\n  其它槽位的下界不一样：")
    for slot, who, raw, tag in [
        ("min_gap", "BC", "0", "间隔 0 合法（不允许同时占用）"),
        ("min_gap", "BC", "-1", "间隔不能为负"),
        ("speed_limit", "T1", "0", "限速 0 等于禁行，得单独表达"),
    ]:
        try:
            print(f"  {slot:11s} 补「{raw}」→ 受理：{_sentence(slot, who, raw)}")
        except SupplyRejected as exc:
            print(f"  {slot:11s} 补「{raw}」→ 拒收 {exc.reason}（{tag}）")

    print("\n---- 三、拒收不改变会话：还能重答 ----\n")
    s = ClarifySession(CAP_Q, store=_facts(TWO))
    s.ask()
    try:
        s.supply("-1")
    except SupplyRejected as exc:
        print(f"  第一次补 -1 → 拒收（{exc.reason}）")
    print(f"  问句没被污染：{s.question!r}")
    print(f"  待补槽位还在：{[x['slot'] for x in s.slots]}")
    out = s.supply("1")
    print(f"  再补 1 → {out['verdict']}，对话轨迹：{[t['role'] for t in out['turns']]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
