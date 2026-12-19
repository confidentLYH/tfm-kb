"""问法探针（N73）：把一批"人话"丢进 `ask_json`，打印动作/结论/码。

用途不是跑测试，而是**改代码前先量一遍**：哪些说法现在能读、哪些读成"签名未实现"、
哪些读成"缺数据"。改完再跑一次，两列并排看差异（`--diff 旧文件`）。

用法：
    python tools/probe_paraphrase.py                 # 打印当前表现
    python tools/probe_paraphrase.py --save base.txt  # 存基线
    python tools/probe_paraphrase.py --diff base.txt  # 与基线对比
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from tfm.llm.contract import ask_json  # noqa: E402

#: 24 条"人话"。分组只是为了看报告方便，不影响判定。
UTTERANCES: list[tuple[str, str]] = [
    ("容量/正说", "BC 区段容量 2，两列车占用是否超容量？"),
    ("容量/口语", "B到C这一段最多能放几列车？现在T1、T2都在上面，会不会挤？"),
    ("容量/别名", "闭塞分区 BC 的通过能力是 2 列，T1 T2 同时在，够不够用"),
    ("容量/窗", "BC 区间容量上限为2，T1从0到8占用，T2从6到10占用，超了吗"),
    ("容量/倒装", "上限 2 列的 B—C 段，T1 [0,8) 和 T2 [6,10) 全在，装得下吗"),
    ("容量/三车", "BC 段通行能力 2 列，T1、T2、T3 三趟车都在，会不会挤爆"),
    ("间隔/口语", "B—C 的最小追踪间隔 3 分钟，T1 8:00 发、T2 8:02 发，违反了吗"),
    ("间隔/够不够", "BC 区间两趟车起码要隔 3 分钟，T1 [0,10)，T2 [12,20)，够不够"),
    ("间隔/正说", "追踪间隔 2，T1 占用 [0,5)，T2 占用 [6,9)，满足最小间隔吗"),
    ("间隔/只有事实", "两列车在 BC 段间隔只有 1 分钟，要求是 3 分钟，违规吗"),
    ("速度/口语", "BC 段限速 80，T1 跑 90，超速了吗"),
    ("速度/中文单位", "T1 在 BC 区段开到 100 公里每小时，那里限速 80，算超速不"),
    ("速度/无区段", "限速 120，这车跑了 132 km/h，超没超"),
    ("速度/倒装", "T1 时速 132，BC 限速 120，是不是超了"),
    ("区段/连字符", "B-C 段容量为1，T1 占用 [0,5)，T2 占用 [5,10)，超容量吗"),
    ("区段/中文到", "B 到 C 之间这段，容量 1，两列车先后占用，会不会撞车"),
    ("区段/站间", "站间 B—C 通行能力 2，T1 [0,6)、T2 [4,9)，够用吗"),
    ("数词/两列", "两列车同时在 BC 段，容量是 2，够用不"),
    ("数词/两小时", "BC 段容量 1，两趟车重叠了 2 个小时，算超吗"),
    ("应澄清/挤", "BC 段现在挤不挤"),
    ("应澄清/晚点", "这趟车会不会晚点"),
    ("应澄清/冲突", "T1 和 T2 在 BC 区间有没有冲突"),
    ("应澄清/容量无数", "BC 段容量是多少"),
    ("应澄清/乱码", "asdf qwer"),
]


def rows() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for tag, q in UTTERANCES:
        r = ask_json(q)
        out[tag] = {
            "q": q,
            "action": r["action"],
            "verdict": r["verdict"],
            "codes": r["codes"],
            "answer": (r["answer"] or "").splitlines()[0][:70],
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", default="")
    ap.add_argument("--diff", default="")
    args = ap.parse_args()

    now = rows()
    base = {}
    if args.diff:
        with open(args.diff, encoding="utf-8") as fh:
            base = json.load(fh)

    changed = 0
    for tag, _q in UTTERANCES:
        cur = now[tag]
        old = base.get(tag)
        mark = "  "
        extra = ""
        if old and (old["action"], old["verdict"], old["codes"]) != (
                cur["action"], cur["verdict"], cur["codes"]):
            changed += 1
            mark = "->"
            extra = f"   (原 {old['action']}/{old['verdict']}/{old['codes']})"
        print(f"{mark} {tag:14s} {cur['action']:8s} {str(cur['verdict']):16s} "
              f"{','.join(cur['codes']) or '-':24s} {cur['answer']}{extra}")

    print()
    if base:
        print(f"变化 {changed} 条 / 共 {len(UTTERANCES)} 条")
    else:
        print(f"共 {len(UTTERANCES)} 条")
    if args.save:
        with open(args.save, "w", encoding="utf-8") as fh:
            json.dump(now, fh, ensure_ascii=False, indent=1)
        print(f"已存基线：{args.save}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
