"""多轮追问的复现脚本：真人不会一次把话说全。

跑法：

    $env:PYTHONPATH="src;."
    python tools/sim_followups.py            # 打印对话
    python tools/sim_followups.py out.json   # 同时落一份机器可读的结果

六组对话，每组第一句是完整问句，后面几句只说「为什么 / 再加… / 改… / 那…段呢」。
统计三件事：承接命中几轮、落兜底几轮、补出来的句子单独重跑结论是否一致。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tfm.explain import answer  # noqa: E402
from tfm.nlu import followup as F  # noqa: E402

DIALOGUES: list[tuple[str, list[str]]] = [
    ("师-1 专业课教师", [
        "BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗",
        "为什么",
        "再加 T3 [10,12) 呢",
        "容量改成 1",
    ]),
    ("师-2 计算机教师", [
        "AB 段最小间隔 3，T1 [0,10)，T2 [8,20)，满足最小间隔吗",
        "间隔改成 12",
        "去掉 T2",
        "去掉 T1",
    ]),
    ("生-1 交通运输本科生", [
        "BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗",
        "那 XY 段呢",
        "再加 T5 [7,9) 呢",
    ]),
    ("生-3 数学系学生", [
        "BC 段容量 1，T1 [0,8)，T2 [6,10)，超容量吗",
        "容量改成 2",
        "为什么",
    ]),
    ("企-1 铁路局工程师", [
        "A—B 段容量 3，T1 [0,5)，T2 [3,8)，T3 [7,12)，超容量吗",
        "去掉 T1",
        "容量改成 2",
    ]),
    ("外-2 记者", [
        "BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗",
        "为什么",
        "进路是什么",        # 换话题：必须断开，不许硬接
    ]),
]


def run(question: str):
    a = answer(question)
    head = (a.text or "").splitlines()[0] if a.text else ""
    fallback = a.action == "refuse" and "没读准" in (a.text or "")
    return a, head, fallback


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    rows = []
    tot_turn = tot_carry = tot_fallback = 0

    for who, lines in DIALOGUES:
        print("=" * 68)
        print(f"[{who}]")
        last: F.Turn | None = None
        carried = fallback = 0
        rec = {"who": who, "turns": [], "carried": 0, "fallback": 0}
        for i, text in enumerate(lines):
            if i == 0:
                a, head, fb = run(text)
                last = F.remember(a, text)
                print(f"  问：{text}")
                print(f"  答：{head}")
                if fb:
                    fallback += 1
                rec["turns"].append({"q": text, "kind": "first", "head": head, "fallback": fb})
                continue

            p = F.plan(text, last)
            if p is not None and p.kind == "why" and last is not None:
                print(f"  问：{text}\n    〔复述〕{F.why_text(last).splitlines()[1]}")
                rec["turns"].append({"q": text, "kind": "why", "replay": True})
                continue
            if p is not None and p.question:
                a, head, fb = run(p.question)
                direct = answer(p.question).verdict
                same = direct == a.verdict
                last = F.adopt(last, p, a, p.question) if last else None
                carried += 1
                print(f"  问：{text}\n    〔承接〕{p.note}\n    补成：{p.question}\n    答：{head}")
                print(f"    自洽：补全句独立重跑 {direct} == 本次 {a.verdict} → {same}")
                rec["turns"].append({"q": text, "kind": p.kind, "rewritten": p.question,
                                     "head": head, "same": same, "fallback": fb})
                continue
            if p is not None and p.question is None:
                print(f"  问：{text}\n    〔承接〕{p.note}")
                rec["turns"].append({"q": text, "kind": p.kind, "refused": p.note})
                continue
            # 不是承接 → 当新问题；换话题要断开，不能硬接
            a, head, fb = run(text)
            if fb:
                fallback += 1
            last = F.remember(a, text)
            print(f"  问：{text}\n    〔不是承接，按新问题〕{head}")
            rec["turns"].append({"q": text, "kind": "new", "head": head, "fallback": fb})

        rec["carried"] = carried
        rec["fallback"] = fallback
        rows.append(rec)
        tot_turn += len(lines)
        tot_carry += carried
        tot_fallback += fallback

    print("=" * 68)
    print(f"合计 {len(DIALOGUES)} 组 / {tot_turn} 轮：承接命中 {tot_carry} 轮，兜底 {tot_fallback} 轮")
    print("「自洽」一列是判据：补出来的句子单独重跑，结论必须与承接后一致。")

    if argv:
        out = Path(argv[0])
        out.write_bytes(json.dumps({"dialogues": rows, "turns": tot_turn,
                                    "carried": tot_carry,
                                    "fallback": tot_fallback},
                                   ensure_ascii=False, indent=2).encode("utf-8"))
        print(f"已写出 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
