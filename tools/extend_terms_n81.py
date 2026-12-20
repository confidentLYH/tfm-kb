"""N81（D-96）：给术语表补「重叠」——12 人试用里数学系学生问「会不会被判成重叠」时无出口。

只加一条，且**负条目**写法：清楚说"本系统不判『重叠是否为违规』，只判两段窗在时间上是否相交"。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data" / "terms" / "terms.jsonl"

ENTRY = {
    "term": "重叠",
    "aliases": ["相交", "交叠", "时间重叠"],
    "def": "两段占用窗在时间上共有的部分不为空。判定式 max(起) < min(止)；"
           "占用窗左闭右开，所以端点相接（max = min）不算重叠。",
    "source": {
        "kind": "project",
        "ref": "src/tfm/numeric/tasks.py 的 _p_interval_overlap",
        "line": 0,
        "quote": "重叠 ⇔ max(起) < min(止)；端点相接不算重叠，因为占用窗左闭右开。",
    },
    "pred": "Occupancy",
    "note": "同一条列车自己的两段窗重叠，本系统判 CONFLICT（一列车不可能同时占区段内两处，"
            "属数据自相矛盾），不是「容量不够」；不同列车重叠才进容量/间隔判定。",
}


def main() -> int:
    rows = [json.loads(l) for l in P.read_text(encoding="utf-8").splitlines() if l.strip()]
    names = {r["term"] for r in rows}
    if ENTRY["term"] in names:
        print("已有「重叠」，跳过")
        return 0
    for a in ENTRY["aliases"]:
        if a in names:
            print(f"别名撞车：{a} 已是独立条目，放弃新增")
            return 1
    rows.append(ENTRY)
    P.write_bytes(b"".join((json.dumps(r, ensure_ascii=False) + "\n").encode("utf-8") for r in rows))
    print(f"术语 {len(rows) - 1} → {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
