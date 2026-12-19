"""示例 46：单列追问「还有别的车吗」，用户到底会怎么答（N69 / D-84）。

系统的问句是「除了 T3，下行还有别的车吗？」。用户不会照字面回答：
「只有 T3」「就 T3 一辆」「就这些」「唯一的」「两列」都是很自然的说法。
本轮之前，这十几种说法里有 19 条会被判成「不是『有』也不是『没有』」直接拒收。
"""

from __future__ import annotations

from tfm.bench.answer_phrases import PHRS, by_family, read

print("[1] 读法一览（每族挑几条）")
for fam, items in by_family().items():
    picks = items[:4]
    line = "  ".join(f"{r['text']}→{read(r['text'])}" for r in picks)
    print(f"  {fam:<10} {line}")

print("\n[2] 本轮修的：否定句里藏着一个肯定字")
for t in ["只有 T3", "就 T3 一辆", "唯一的", "就这些", "全在这了", "只此一列"]:
    print(f"  「{t}」→ {read(t)}")

print("\n[3] 含否定字却是肯定")
for t in ["不止一列", "不只一列", "不仅一列"]:
    print(f"  「{t}」→ {read(t)}")

print("\n[4] 故意拒收（N46 的边界，不是缺陷）")
for t in ["不", "不确定", "看情况", "对不上"]:
    print(f"  「{t}」→ {read(t)}")

print("\n[5] 端到端：答「只有 T3」能走到结论吗")
from tfm.bench.cases_direction import DIR3  # noqa: E402
from tfm.bench.verifiable import _facts  # noqa: E402
from tfm.llm.dialog import converse  # noqa: E402

p = converse("BC 区段容量 2，只算下行，是否超容量？",
             {"other_trains": "只有 T3"}, store=_facts(DIR3))
print(f"  action={p['action']}  verdict={p['verdict']}  codes={p['codes']}")
print(f"  turns={[(t.get('slot'), t.get('action')) for t in p['turns']]}")

print("\n[6] 报列车数也算数")
for t in ["两列", "三趟", "2"]:
    print(f"  「{t}」→ {read(t)}")

assert all(read(r["text"]) == r["expect"] for r in PHRS), "表与实测不一致"
print(f"\n全表 {len(PHRS)} 条，声明与实测一致")
print("[OK] 46_answer_phrases")
