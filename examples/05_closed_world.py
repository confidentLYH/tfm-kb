"""N27 示例：限速来源封闭如何把 UNKNOWN 变成可反证的 REFUTED。

跑法：

    $env:PYTHONPATH="src;."; python examples/05_closed_world.py

场景：T1 以 100 km/h 通过区段 BC，区段限速 120 km/h，题面没有提列车级限速。
- 不知道"限速来源是否查全"时，只能答 UNKNOWN（开放世界：没记录 ≠ 没有）；
- 一旦库里声明了 `LimitsClosed(Section_BC)`，就可以答 REFUTED——并且这个结论
  会把"用了封闭假设"写进诊断，供审计。
"""

from __future__ import annotations

from tfm.gate import Gate
from tfm.knowledge.closure import closed_predicates
from tfm.knowledge.facts import Fact, FactStore
from tfm.knowledge.rules import RuleStore
from tfm.tsrl import compile_source, parse

SRC = """
module DemoRail {
  class Train { HasTrainSpeed(Train, Float); Limit(Train, Float); };
  class Track { SectionSpeedLimit(Track, Float); };
  relation Occupies(Train, Track);
  rule SpeedWarning(t) :- HasTrainSpeed(t, s), Occupies(t, tr), SectionSpeedLimit(tr, l), s > l;
  rule SpeedWarning(t) :- HasTrainSpeed(t, s), Limit(t, l), s > l;
}
functional HasTrainSpeed(Train, Float);
"""

BASE = ["HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
        "SectionSpeedLimit(Section_BC, 120)"]


def build(*extra: str) -> FactStore:
    s = FactStore()
    for t in (*BASE, *extra):
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def show(title: str, store: FactStore, res, rules) -> None:
    closure = closed_predicates(store, section="Section_BC", train="T1")
    gate = Gate(store, rules, res.ontology, **closure.as_kwargs())
    d = gate.decide("SpeedWarning(T1)")
    print(f"{title}")
    print(f"  封闭声明：{'有' if closure.ok else '无'}（{closure.reason}）")
    print(f"  结论：{d.verdict.value}  诊断：{d.codes}  理由：{d.reason}")
    for f in d.findings:
        if "closed" in f.detail:
            print(f"  封闭假设：{f.detail['closed']}")
    print()


def main() -> int:
    res = compile_source(SRC)
    assert res.ok, [str(d) for d in res.errors()]
    rules, _ = RuleStore.from_statements(res.statements)

    print(__doc__.strip().splitlines()[0])
    print()
    show("① 未声明封闭（默认）", build(), res, rules)
    show("② 声明 LimitsClosed(Section_BC)", build("LimitsClosed(Section_BC)"), res, rules)

    # 反例：声明写在了别的区段上，不会顺带把 BC 也封闭
    show("③ 声明写在别的区段 Section_XY 上",
         build("LimitsClosed(Section_XY)"), res, rules)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
