"""N15：时点投影——把 4 元占用窗按 `as_of` 投影成 2 元时点态（决策 D-23）。

这一层存在的唯一理由：规则语言没有区间算术，`Occupies/2` 才是规则头能匹配的形态。
所以"让规则用上占用窗"必须发生在进推理之前，且必须逐条钉住下面这些边界：

- 半开区间：`From ≤ as_of < To`；
- 止端 `"open"` 绝不投影（宁可少一条事实，也不能凭空证明结论）；
- 不写回原库（投影只进视图副本）；
- 不给 `as_of` 就不投影（不设默认时刻）。
"""

from __future__ import annotations

import pytest

from tfm.gate import Gate
from tfm.knowledge import Fact, FactStore, project_occupancy
from tfm.knowledge.rules import RuleStore
from tfm.tsrl import compile_source, parse

SRC = """
module Proj {
  class Train { };
  relation Occupies(Train, String);
  relation Occupancy(Train, String, Float, String);
  relation Busy(String);
  rule Busy(s) :- Occupies(t, s);
}
"""


def _facts(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


@pytest.fixture(scope="module")
def compiled():
    res = compile_source(SRC)
    assert res.ok, [str(d) for d in res.errors()]
    return res


@pytest.fixture(scope="module")
def rules(compiled):
    rs, _ = RuleStore.from_statements(compiled.statements)
    return rs


BASE = ("Occupancy(T1, Section_BC, 10, 20)", 'Occupancy(T2, Section_XY, 12, "open")')


# ---------------------------------------------------------------- 投影本身
def test_projects_window_containing_as_of():
    p = project_occupancy(_facts(*BASE), 15.0)
    assert [f.text for f in p.derived] == ["Occupies(T1, Section_BC)"]
    assert p.rows[0]["state"] == "projected"


def test_half_open_left_inclusive():
    p = project_occupancy(_facts(*BASE), 10.0)
    assert [f.text for f in p.derived] == ["Occupies(T1, Section_BC)"]


def test_half_open_right_exclusive():
    """as_of == To 不算占用：`[10,20)` 与 `[20,30)` 在 20 时刻不冲突。"""
    p = project_occupancy(_facts(*BASE), 20.0)
    assert p.derived == ()
    assert p.rows[0]["state"] == "outside"


def test_open_end_never_projected():
    p = project_occupancy(_facts(*BASE), 15.0)
    assert "unbound" in p.diagnostics
    row = [r for r in p.rows if r["train"] == "T2"][0]
    assert row["state"] == "open"
    assert not any("Section_XY" in f.text for f in p.derived)


def test_projection_does_not_mutate_store():
    s = _facts(*BASE)
    before = len(s)
    project_occupancy(s, 15.0)
    assert len(s) == before
    assert not any(f.pred == "Occupies" for f in s.facts())


def test_derived_fact_is_marked_and_traceable():
    p = project_occupancy(_facts(*BASE), 15.0)
    f = p.derived[0]
    assert f.kind == "derived" and f.source == "projection"
    assert "Occupancy(T1, Section_BC, 10, 20)" in f.evidence
    assert f.t_valid == (10.0, 20.0)


def test_existing_point_fact_is_not_duplicated():
    s = _facts(*BASE, "Occupies(T1, Section_BC)")
    p = project_occupancy(s, 15.0)
    assert p.derived == ()
    row = [r for r in p.rows if r["train"] == "T1"][0]
    assert row["state"] == "dup"


def test_malformed_start_is_reported_not_raised():
    p = project_occupancy(_facts('Occupancy(T1, Section_BC, "x", 20)'), 15.0)
    assert p.derived == ()
    assert p.rows[0]["state"] == "malformed"


# ---------------------------------------------------------------- 接进守卫
def test_gate_entails_only_inside_window(compiled, rules):
    s = _facts(*BASE)
    g = Gate(s, rules, compiled.ontology)
    assert g.decide("Busy(Section_BC)", as_of=15.0).verdict.value == "ENTAILED"
    assert g.decide("Busy(Section_BC)", as_of=9.0).verdict.value == "UNKNOWN"
    assert g.decide("Busy(Section_BC)", as_of=20.0).verdict.value == "UNKNOWN"


def test_gate_without_as_of_does_not_project(compiled, rules):
    g = Gate(_facts(*BASE), rules, compiled.ontology)
    assert g.decide("Busy(Section_BC)").verdict.value == "UNKNOWN"
    assert g.last_projection is None


def test_gate_projection_can_be_switched_off(compiled, rules):
    g = Gate(_facts(*BASE), rules, compiled.ontology, project=False)
    assert g.decide("Busy(Section_BC)", as_of=15.0).verdict.value == "UNKNOWN"
    assert g.last_projection is None


def test_open_window_leaves_gate_unknown_with_diagnostic(compiled, rules):
    g = Gate(_facts(*BASE), rules, compiled.ontology)
    d = g.decide("Busy(Section_XY)", as_of=15.0)
    assert d.verdict.value == "UNKNOWN"
    assert "unbound" in g.last_projection.diagnostics
