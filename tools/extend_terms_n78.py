# -*- coding: utf-8 -*-
"""N78（D-93）：术语表扩源——补 7 条「项目操作性定义 / 明确不覆盖」条目。

原则（写在文件里，也写进文档）：
    没有原文就不许造 A 级条目。这 8 条全部是 P 级，`source.quote` 写的是
    「本系统怎么用这个词」，不是「标准怎么说」——两件事绝不混。
"""
from __future__ import annotations

import json
from pathlib import Path

P = Path("data/terms/terms.jsonl")

NEW = [
    {
        "term": "余量",
        "aliases": ["slack", "剩余能力"],
        "def": "本系统的操作性定义：容量减去同时占用峰值后的空位数（`slack = capacity - peak`）。",
        "source": {"kind": "project", "ref": "项目定义（本系统）", "line": 0,
                   "quote": "余量是**瞬时空位**，不等于可以加开一列车：加车要求整段连续空位，余量 1 可能仍然加不进去。"},
        "note": "这条是本系统最容易被误读的量，所以结论句里恒带「不等于可加车」的限定。",
    },
    {
        "term": "需求",
        "aliases": ["交通需求", "demand"],
        "def": "本系统的操作性定义：题面给出的到达量或占用需求（如 veh/h、列车数），与「能力」相比得出是否超出。",
        "source": {"kind": "project", "ref": "项目定义（本系统）", "line": 0,
                   "quote": "能力 1800、需求 1950 → 超出 150，判「不成立」；这是数值题的典型形态，不涉及排队论。"},
        "note": "本系统不建需求预测模型；需求必须由你给。",
    },
    {
        "term": "开闭区间",
        "aliases": ["左闭右开", "端点开闭", "half-open"],
        "def": "本系统的操作性约定：占用窗默认写作 `[起, 止)`——起点那一刻算占用，止点那一刻不算。",
        "source": {"kind": "project", "ref": "项目定义（本系统）", "line": 0,
                   "quote": "`[0,8)` 与 `[8,10)` 是「首尾相接」，不是重叠；`[0,8]` 与 `[8,10]` 在 8 这一刻重合，要单说。"},
        "note": "题面用闭区间时按闭区间算；`Occupancy/4` 没有开闭位，所以库里只存 `[起, 止)`。",
    },
    {
        "term": "方向口径",
        "aliases": ["按方向", "分方向", "合并口径"],
        "def": "本系统的操作性定义：上下行是分别计峰值（复线假设），还是合并计峰值。口径不明时按合并算，并在证据里写明。",
        "source": {"kind": "project", "ref": "项目定义（本系统）", "line": 0,
                   "quote": "「按方向」三个字必须由用户说出来（N57）；方向本身还要从库里的 Travels 读，读不到就拒判。"},
        "note": "「只算上行」「不把下行算进来」是同一件事的不同说法，N62–N64 已归到同一个开关。",
    },
    {
        "term": "晚点",
        "aliases": ["延误", "delay"],
        "def": "**本系统不判晚点**：判定晚点需要一个计划时刻基准，而本系统没有时刻表、没有实时数据。",
        "source": {"kind": "project", "ref": "项目定义（本系统）", "line": 0,
                   "quote": "「会不会晚点」属预测类，系统会给转交交接单（N77），说明缺历史运行数据与预测模型。"},
        "note": "唯一例外：题面把延误当成已给的量（如「T1 计划 0 时进入、实际 2 时进入」），此时它只是算术。",
    },
    {
        "term": "拥堵",
        "aliases": ["拥挤", "congestion"],
        "def": "**本系统不判拥堵**：拥堵是流量/密度/速度的综合状态，需要交通流数据与评价指标；本系统只判「占用是否超容量」。",
        "source": {"kind": "project", "ref": "项目定义（本系统）", "line": 0,
                   "quote": "「容量 2、来了 3 列车」判的是占用超限，不是「拥堵」；两者相关但不是同一件事，不能互相替换。"},
        "note": "把「超容量」说成「拥堵」会引入本系统没有的语义——这是红线上的一条。",
    },
    {
        "term": "转交",
        "aliases": ["handoff", "交接单"],
        "def": "本系统的操作性定义：当问题属于预测 / 优化 / 实时 / 闲聊四类时，系统不答，而是给出「缺什么、从哪来、我能答的那一小块」的结构化交接单。",
        "source": {"kind": "project", "ref": "项目定义（本系统）", "line": 0,
                   "quote": "转交不等于能力评价：它只说「我不做这一类」，不替别的系统打包票。"},
        "note": "契约里对应 `handoff` 字段（N77 / D-92）。",
    },
]


def main() -> int:
    rows = [json.loads(l) for l in P.read_text(encoding="utf-8").splitlines() if l.strip()]
    have = {r["term"] for r in rows}
    added = 0
    for item in NEW:
        if item["term"] in have:
            print(f"[skip] 已存在：{item['term']}")
            continue
        rows.append(item)
        added += 1
    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n"
    P.write_bytes(text.encode("utf-8"))
    n_std = sum(1 for r in rows if r["source"]["kind"] != "project")
    print(f"[OK] 术语 {len(rows)} 条（新增 {added}）：标准 {n_std} + 项目定义 {len(rows) - n_std}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
