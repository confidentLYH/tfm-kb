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


def _print_out(q: str, out: dict, as_json: bool) -> None:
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


def show(q: str, store, as_json: bool, plan=None, prev=None):
    """答一句，并给出两样东西：可承接的上一轮（`Turn` 或 None）、待补全的会话（或 None）。"""
    from tfm.explain import answer as _answer
    from tfm.llm.dialog import ClarifySession
    from tfm.modes.clarify_en import EnglishClarify
    from tfm.modes.lang import is_english
    from tfm.nlu import followup as _followup
    from tfm.nlu import need as _need

    # 用 `ask_json` 而不是 `answer`：只有它有 `caveats`（「容量取自题面」这类边界话）
    # 和 `clarify`（追问的槽位）。只打印 `answer.text` 会把这些丢掉。
    out = ask_json(q, store=store)
    _print_out(q, out, as_json)

    # N83：这一轮是「缺一格」的追问 → 下一句大概率就是来补这一格的，
    # 挂一个会话，让下一句走 `supply()`，而不是被当成一句全新的问话重读。
    # N84：计算题缺参数（缺速度 / 缺用时）的 clarify 列表是空的，挂 `MissingNeed`：
    # 下一句只给一个带单位的数（「80 km/h」）就拼回题面再算。
    sess = None
    if out.get("action") == "clarify":
        need = _need.from_response(out, store=store)
        if need is not None:
            sess = need
        elif out.get("clarify"):
            if is_english(q):
                sess = EnglishClarify(q, out, store=store)
            else:
                sess = ClarifySession(q, store=store)
            sess.ask()  # 让会话里留下这一轮的槽位（supply 要靠它定位补哪一格）

    # N82：把这一轮收成「可承接的上一轮」。非判定题（释义 / 元信息 / 转交 / 计算）
    # 没有规范句，`remember` 返回 None —— 下一句追问就不会硬接。
    ans = _answer(q, store=store)
    turn = _followup.remember(ans, q)
    if turn is None and plan is not None and prev is not None:
        turn = _followup.adopt(prev, plan, ans, q)
    return turn, sess


def _supply(sess, line: str, store, as_json: bool):
    """上一轮在等补一格：这一句先当补充喂给会话。

    返回 `(turn, sess, handled)`：`handled=False` 表示这句话没被受理、也没法当补充，
    调用方应把它当新问题处理（不把用户卡在补全里）。
    """
    from tfm.explain import answer as _answer
    from tfm.llm.dialog import SupplyRejected
    from tfm.nlu import followup as _followup
    from tfm.nlu import need as _need

    # N91：与网页/HTTP 会话壳对齐——补格等待态收到「为什么」不当槽位没收：
    # 复述待补说明、保持等待态、不消耗拒绝次数。
    if _followup._is_why(line):
        from tfm.modes.lang import is_english
        if hasattr(sess, "turns"):
            out = sess.ask()
            lead = ("You are asking why no verdict has been given yet—the system is still waiting "
                    "for one missing item; the original message follows:\n") if is_english(line) else \
                   "你在问为什么还没给出结论——系统还在等上一格，原话如下：\n"
            print("\n" + lead + str(out.get("answer") or ""))
        elif hasattr(sess, "out"):
            base = str((sess.out or {}).get("answer") or "")
            lead = ("You are asking why no verdict has been given yet—the system is still waiting "
                    "for one missing item; the original message follows:\n") if is_english(line) else \
                   "你在问为什么还没给出结论——系统还在等上一格，原话如下：\n"
            print("\n" + lead + base)
        elif hasattr(sess, "missing") and sess.missing:
            target = sess.missing[0]
            hint = {
                "速度": "给一个带单位的数就行，例如「80 km/h」或「80 公里每小时」",
                "距离": "给一个带单位的数就行，例如「120 km」",
                "用时": "给一个带单位的数就行，例如「2 小时」或「90 分钟」",
            }.get(target, "给一个带单位的数")
            print(f"\n你在问为什么还没给出结论——系统还在等「{target}」：{hint}。")
        else:
            print("\n你在问为什么还没给出结论——系统还在等上一格。")
        return None, sess, True

    try:
        out = sess.supply(line)
    except SupplyRejected as exc:
        n = getattr(sess, "_rejects", 0) + 1
        sess._rejects = n
        if n >= 2:
            # 连着两句都不像在补这一格：别把人卡在补全里，这一句当新问题处理
            return None, None, False
        if getattr(sess, "lang", "") == "en":
            print(f"\n[Not accepted] {exc.hint}")
            print("  This cannot be used as a supplement; say cancel or ask a new question in full.")
        else:
            print(f"\n〔没收〕{exc.hint}")
            print("　这句没法当成补充；要放弃这一格就说「取消」，或者把新问题直接问出来。")
        return None, sess, True

    _print_out(line, out, as_json)
    if out.get("action") == "clarify":
        # 还缺别的格：计算题缺项换成新的 MissingNeed（题面已拼进刚补的那个数），否则照旧
        return None, (_need.from_response(out, store=sess._store_now()) or sess), True

    # 补全之后：题面已被改写过（`sess.question` 就是补完的那句话），
    # 拿它重跑一次只有为了拿「可承接的上一轮」——结论与这一轮一致（下面这行直接复用 out）。
    ans = _answer(sess.question, store=sess._store_now())
    turn = _followup.recall(sess.question, ans)
    return turn, None, True


def _handle(line: str, store, last, as_json: bool, sess=None):
    """交互模式的一句：补格 / 承接上一轮 / 新问题，三条路选一条。返回 `(last, sess)`。"""
    from tfm.explain import answer as _answer
    from tfm.llm.dialog import ClarifySession
    from tfm.nlu import followup as _followup

    # ⓪ 上一轮在等补一格（N83）：先试着当补充喂进去
    if sess is not None:
        if line in ("取消", "算了", "不补了", "不答了", "/cancel"):
            print("\n〔放弃〕这一格不补了，重新问一个吧。")
            return None, None
        turn, sess2, handled = _supply(sess, line, store, as_json)
        if handled:
            return turn, sess2
        sess = None                   # 没受理 → 这一句当新问题处理

    plan = _followup.plan(line, last)
    if plan is not None and plan.kind == "orphan":
        # 第一句就是「为什么」：不是没读准，是缺上一句，直接把话说明白
        print(f"\n问：{line}\n{plan.note}")
        return last, None

    if plan is not None and plan.kind == "need_window":
        # 说要加一段却没说哪列车、几点到几点：问清楚，不编一段窗
        print(f"\n问：{line}\n〔承接〕{plan.note}")
        return last, None

    if plan is not None and plan.kind == "why" and last is not None:
        from tfm.modes.lang import is_english
        why = _followup.why_text(last, english=is_english(line))
        if as_json:
            print(json.dumps({"question": line, "action": "explain_previous",
                              "answer": why}, ensure_ascii=False))
            return last, None
        print(f"\n问：{line}")
        print(why)
        return last, None  # 复述不改上下文

    if plan is not None and plan.kind != "why":
        if plan.question is None:
            print(f"\n〔承接〕{plan.note}")
            return last, None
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
    print("系统追问「缺一格」时，直接下一行把那一格补上就行（说「取消」放弃）。")
    last = None
    sess = None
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
        if sess is None and line in ("取消", "算了", "不补了", "不答了", "/cancel"):
            print("现在没有待补的格。")
            continue
        last, sess = _handle(line, store, last, args.json, sess)
    return 0


if __name__ == "__main__":
    sys.exit(main())
