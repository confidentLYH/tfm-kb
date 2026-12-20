"""终端问一句：`python tools/ask.py "你的问题"`。

这不是「再包一层界面」——项目本来只有一个入口形态（`answer()` 函数 / JSONL 批处理），
想当场问一句就得写三行 Python。这个脚本把那三行固定下来，顺便把「结论 / 码 / 依据 / 不能说的话」
分四段打印，免得只看见一句「未超过容量」就以为万事大吉。

用法：

    # 一句话（无事实库：只能做纯题面推理，缺数据会追问）
    python tools/ask.py "T1 占用 [0,8)，T2 占用 [6,10)，BC 区段容量 2，是否超容量？"

    # 带事实库（推荐：库里放占用窗与方向）
    python tools/ask.py "BC 区段容量 2，是否超容量？" ^
        --facts "Travels(T1, Section_BC, \"up\")" "Occupancy(T1, Section_BC, 0, 8)" ^
                "Occupancy(T2, Section_BC, 6, 10)"

    # 交互模式（一行一个问题；/facts 设事实，/quit 退出）
    python tools/ask.py

    # 机器读：只出 JSON
    python tools/ask.py "……" --facts "……" --json
"""

from __future__ import annotations

import argparse
import json
import sys

from tfm.llm.contract import ask_json
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse


def build_store(facts: list[str]) -> FactStore:
    """事实串 → `FactStore`。一条写错就整批报错，不吞。"""
    store = FactStore()
    for i, text in enumerate(facts, 1):
        raw = text.strip().rstrip(";")
        try:
            atoms = parse(f"fact {raw};")
        except Exception as exc:  # 语法错要指到第几条，不能只说「解析失败」
            raise SystemExit(f"第 {i} 条事实解析失败：{text}\n  {exc}") from None
        for node in atoms:
            store.add(Fact.from_ast(node.atom))
    return store


def show(q: str, store, as_json: bool, plan=None, prev=None):
    # 用 `ask_json` 而不是 `answer`：只有它有 `caveats`（「容量取自题面」这类边界话）
    # 和 `clarify`（追问的槽位）。只打印 `answer.text` 会把这些丢掉。
    out = ask_json(q, store=store)
    if as_json:
        print(json.dumps(out, ensure_ascii=False))
        return out

    print(f"\n问：{q}")
    print(f"答：{out.get('answer')}")
    codes = ", ".join(out.get("codes") or []) or "无"
    print(f"〔动作〕{out.get('action')}　〔结论〕{out.get('verdict')}　〔码〕{codes}")
    for slot in out.get("clarify") or []:
        print(f"〔缺一格〕{slot.get('slot')} → {slot.get('ask')}")
    for c in out.get("caveats") or []:
        print(f"〔注意〕{c}")

    # N82：把这一轮收成「可承接的上一轮」。非判定题（释义 / 元信息 / 转交 / 计算）
    # 没有规范句，`remember` 返回 None —— 下一句追问就不会硬接。
    from tfm.explain import answer as _answer
    from tfm.nlu import followup as _followup

    ans = _answer(q, store=store)
    turn = _followup.remember(ans, q)
    if turn is None and plan is not None and prev is not None:
        turn = _followup.adopt(prev, plan, ans, q)
    return turn


def _handle(line: str, store, last, as_json: bool):
    """交互模式的一句：先看是不是承接上一轮，再决定「复述 / 补全后重判 / 当新问题」。"""
    from tfm.nlu import followup as _followup

    plan = _followup.plan(line, last)
    if plan is not None and plan.kind == "orphan":
        # 第一句就是「为什么」：不是没读准，是缺上一句，直接把话说明白
        print(f"\n问：{line}\n{plan.note}")
        return last

    if plan is not None and plan.kind == "need_window":
        # 说要加一段却没说哪列车、几点到几点：问清楚，不编一段窗
        print(f"\n问：{line}\n〔承接〕{plan.note}")
        return last

    if plan is not None and plan.kind == "why" and last is not None:
        if as_json:
            print(json.dumps({"question": line, "action": "explain_previous",
                              "answer": _followup.why_text(last)}, ensure_ascii=False))
            return last
        print(f"\n问：{line}")
        print(_followup.why_text(last))
        return last  # 复述不改上下文

    if plan is not None and plan.kind != "why":
        if plan.question is None:
            print(f"\n〔承接〕{plan.note}")
            return last
        print(f"\n〔承接〕{plan.note}——按上一问补成：{plan.question}")
        return show(plan.question, store, as_json, plan=plan, prev=last)

    return show(line, store, as_json)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python tools/ask.py", description="向 tfm 问一句话。")
    ap.add_argument("question", nargs="?", help="问题；省略则进入交互模式")
    ap.add_argument("--facts", nargs="*", default=[], help="事实串，可多条")
    ap.add_argument("--json", action="store_true", help="只输出 JSON")
    args = ap.parse_args(argv)

    store = build_store(args.facts) if args.facts else None

    if args.question:
        _handle(args.question, store, None, args.json)
        return 0

    print("交互模式：一行一个问题。/facts 事实串… 设事实，/store 看事实，/quit 退出。")
    print("可以直接接着上一句问：为什么 / 再加 T3 [10,12) / 去掉 T2 / 容量改成 1 / 那 XY 段呢")
    last = None
    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line in ("/quit", "/exit", "/q"):
            break
        if line == "/store":
            print(f"当前 {len(store) if store else 0} 条事实")
            continue
        if line.startswith("/facts "):
            store = build_store(line[len("/facts "):].split(";"))
            print(f"已加载 {len(store)} 条事实")
            continue
        last = _handle(line, store, last, args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
