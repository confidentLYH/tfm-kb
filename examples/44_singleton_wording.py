"""示例 44：过滤后只剩一列时，别把「我剔掉了」说成「库里缺车」（N67 / D-82）。

同一条题面，改动前后读起来完全不一样：
- 前：「库里只登记了 T3 一条占用窗，判不了重叠」
- 后：「题面要求只算下行：这个方向目前只有 T3 一列……不是库里缺车，是过滤后只剩一列」
判定一个字没动（仍是 clarify / unbound），只有措辞变了。
"""

from __future__ import annotations

from tfm.bench.cases_direction import DIR3
from tfm.bench.verifiable import _facts
from tfm.explain.answer import answer

STORE = _facts(DIR3)
ONE = _facts(("Occupancy(T1, Section_BC, 10, 20)",))


def show(title: str, text: str, store=None) -> None:
    r = answer(text, store=store if store is not None else STORE)
    print(f"\n--- {title}")
    print(f"  题面：{text}")
    print(f"  结论：{r.verdict}  码：{r.codes}")
    print(f"  说明：{(r.detail or {}).get('note')}")
    for m in (r.detail or {}).get("missing") or []:
        print(f"  追问：{m.get('ask')}")


print("[1] 只算下行 → 只剩一列（措辞已改）")
show("only", "BC 区段容量 2，只算下行，是否超容量？")

print("\n[2] 上行不算 → 同一件事的另一种说法，措辞跟着走")
show("exclude", "BC 区段容量 2，上行不算，是否超容量？")

print("\n[3] 对照：没有过滤器的单窗，说「库里只登记了」是准确的，不改")
show("未过滤", "BC 区段容量 2，是否超容量？", store=ONE)

print("\n[4] 对照：保留侧有 2 列，正常判定，不受影响")
show("两列", "BC 区段容量 2，只算上行，是否超容量？")

print("\n[OK] 44_singleton_wording")
