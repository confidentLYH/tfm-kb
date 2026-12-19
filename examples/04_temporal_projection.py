"""示例 04：占用窗 → 时点态（N15 时点投影）。

运行：

    $env:PYTHONPATH="src;."
    python examples/04_temporal_projection.py

看的是同一句查询 `Busy(Section_BC)` 在不同 `as_of` 下的判定：只有落在 `[10,20)` 内
才 `ENTAILED`。这不是"给规则加了个时间参数"，而是**规则真的吃到了库里的事实**。
"""

from __future__ import annotations

from tfm.gate import Gate
from tfm.knowledge import Fact, FactStore
from tfm.knowledge.rules import RuleStore
from tfm.tsrl import compile_source, parse

SRC = """
module Demo {
  class Train { };
  relation Occupies(Train, String);
  relation Occupancy(Train, String, Float, String);
  relation Busy(String);
  rule Busy(s) :- Occupies(t, s);
}
"""


def main() -> int:
    res = compile_source(SRC)
    if not res.ok:
        for d in res.errors():
            print("编译错误:", d)
        return 1
    rules, _ = RuleStore.from_statements(res.statements)

    store = FactStore()
    for text in ("Occupancy(T1, Section_BC, 10, 20)",
                 'Occupancy(T2, Section_XY, 12, "open")'):
        store.add(Fact.from_ast(parse(f"fact {text};")[0].atom))

    print("知识库只有区间事实：")
    for f in store.facts():
        print("  ", f.text)
    print()

    gate = Gate(store, rules, res.ontology)
    for as_of in (9.0, 10.0, 15.0, 19.999, 20.0, None):
        d = gate.decide("Busy(Section_BC)", as_of=as_of)
        proj = gate.last_projection
        row = "" if proj is None else next(
            r for r in proj.rows if r["train"] == "T1")["state"]
        print(f"as_of={as_of!s:<7} 派生={0 if proj is None else proj.n_derived} "
              f"窗处置={row or '未投影':<10} 判定={d.verdict.value}")

    d = gate.decide("Busy(Section_XY)", as_of=15.0)
    print(f"\n止端 open 的窗：判定={d.verdict.value} "
          f"诊断={gate.last_projection.diagnostics}")
    print("  说明：open 不投影，宁可答不知道，也不凭空证明")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
