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


def show(q: str, store, as_json: bool) -> None:
    # 用 `ask_json` 而不是 `answer`：只有它有 `caveats`（「容量取自题面」这类边界话）
    # 和 `clarify`（追问的槽位）。只打印 `answer.text` 会把这些丢掉。
    out = ask_json(q, store=store)
    if as_json:
        print(json.dumps(out, ensure_ascii=False))
        return

    print(f"\n问：{q}")
    print(f"答：{out.get('answer')}")
    codes = ", ".join(out.get("codes") or []) or "无"
    print(f"〔动作〕{out.get('action')}　〔结论〕{out.get('verdict')}　〔码〕{codes}")
    for slot in out.get("clarify") or []:
        print(f"〔缺一格〕{slot.get('slot')} → {slot.get('ask')}")
    for c in out.get("caveats") or []:
        print(f"〔注意〕{c}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python tools/ask.py", description="向 tfm 问一句话。")
    ap.add_argument("question", nargs="?", help="问题；省略则进入交互模式")
    ap.add_argument("--facts", nargs="*", default=[], help="事实串，可多条")
    ap.add_argument("--json", action="store_true", help="只输出 JSON")
    args = ap.parse_args(argv)

    store = build_store(args.facts) if args.facts else None

    if args.question:
        show(args.question, store, args.json)
        return 0

    print("交互模式：一行一个问题。/facts 事实串… 设事实，/store 看事实，/quit 退出。")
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
        show(line, store, args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
