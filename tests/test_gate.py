"""N2 守门器（K4）契约测试：六态、诊断、预算、视图裁剪。

设计稿：`docs/N2_DESIGN.md`。这里只用**手写探针**，不碰 bench——
B3/B4 要等 N3 的双时间才有意义，本阶段不拿假覆盖换好看的数字。
"""

from __future__ import annotations

import pytest

from tfm.gate import Budget, Gate, Verdict, goal_of
from tfm.knowledge.facts import Fact, FactStore
from tfm.knowledge.rules import RuleStore
from tfm.tsrl import compile_source, parse

SRC = """
module GateFix {
  class Train { HasTrainSpeed(Train, Float); OverSpeed(Train); };
  class Track { SectionSpeedLimit(Track, Float); };
  relation Occupies(Train, Track);
  rule OverSpeed(t) :- HasTrainSpeed(t, s), Occupies(t, tr), SectionSpeedLimit(tr, l), s > l;
}
functional HasTrainSpeed(Train, Float);
fact HasTrainSpeed(T1, 118);
fact HasTrainSpeed(T2, 130);
fact Occupies(T1, BC);
fact Occupies(T2, BC);
fact SectionSpeedLimit(BC, 120);
"""


@pytest.fixture(scope="module")
def compiled():
    res = compile_source(SRC)
    assert res.ok, [str(d) for d in res.errors()]
    return res


@pytest.fixture(scope="module")
def store(compiled):
    return FactStore.load(compiled.statements)


@pytest.fixture(scope="module")
def rules(compiled):
    rs, _ = RuleStore.from_statements(compiled.statements)
    return rs


@pytest.fixture()
def gate(store, rules, compiled):
    return Gate(store, rules, compiled.ontology)


def _fact(atom_text: str, **kw) -> Fact:
    atom = parse(f"fact {atom_text};")[0].atom
    return Fact.from_ast(atom, **kw)


# ---------------------------------------------------------------- 六态各一

def test_entailed(gate):
    d = gate.decide("HasTrainSpeed(T1, 118)")
    assert d.verdict is Verdict.ENTAILED
    assert d.codes == ()
    assert d.steps, "ENTAILED 必须带证据链"


def test_entailed_via_rule(gate):
    d = gate.decide("OverSpeed(T2)")
    assert d.verdict is Verdict.ENTAILED
    assert any(s.get("kind") == "rule" for s in d.steps)


def test_refuted_by_rule(gate):
    """T1 速度 118 未超 120：规则路径被数据否证，应判不成立而不是"不知道"。"""
    d = gate.decide("OverSpeed(T1)")
    assert d.verdict is Verdict.REFUTED
    assert d.codes == ("rule",)


def test_refuted_by_functional(gate):
    d = gate.decide("HasTrainSpeed(T1, 126)")
    assert d.verdict is Verdict.REFUTED
    assert d.codes == ("numeric",)
    assert d.findings[0].detail["alternatives"] == ["118"]


def test_unknown_missing_evidence(gate):
    """T9 没有任何速度记录：缺观测 ≠ 没超速。"""
    d = gate.decide("OverSpeed(T9)")
    assert d.verdict is Verdict.UNKNOWN
    assert d.codes == ("evidence",)
    assert d.findings[0].detail["pred"] == "HasTrainSpeed"


def test_unknown_no_rule(store, compiled):
    g = Gate(store, RuleStore(), compiled.ontology)
    d = g.decide("OverSpeed(T1)")
    assert d.verdict is Verdict.UNKNOWN
    assert d.codes == ("rule",)


def test_conflict_before_proof(store, rules, compiled):
    """两条互斥来源同时存在：必须先判 CONFLICT，不能因先入库而采信。"""
    s = store.snapshot()
    s.add(_fact("HasTrainSpeed(T1, 126)", source="乙"))
    g = Gate(s, rules, compiled.ontology)
    d = g.decide("HasTrainSpeed(T1, 118)")
    assert d.verdict is Verdict.CONFLICT, d.reason
    assert d.codes == ("evidence",)
    assert sorted(d.findings[0].detail["values"]) == ["118", "126"]


def test_not_applicable_signature(gate):
    d = gate.decide("NoSuchPredicate(T1)")
    assert d.verdict is Verdict.NOT_APPLICABLE
    assert d.codes == ("signature",)


def test_not_applicable_shape(gate):
    d = gate.decide(parse("fact HasTrainSpeed(T1, 118);")[0].atom.args[0])   # 一个常量不是命题
    assert d.verdict is Verdict.NOT_APPLICABLE
    assert d.codes == ("syntax",)


def test_goal_with_variable_is_not_a_proposition(gate):
    # 变量以小写开头（D-03），大写是常量，所以这里必须写 `s` 而不是 `S`
    d = gate.decide("HasTrainSpeed(T1, s)")
    assert d.verdict is Verdict.NOT_APPLICABLE
    assert d.codes == ("syntax",)


def test_uppercase_is_a_constant_not_a_variable(gate):
    """`S` 是常量而非变量：它是一条封闭命题，只是查无此值。"""
    d = gate.decide("HasTrainSpeed(T1, S)")
    assert d.verdict is Verdict.REFUTED
    assert d.codes == ("numeric",)


# ---------------------------------------------------------------- 否定

def test_negation_flips_entailed(gate):
    d = gate.decide("not OverSpeed(T2)")
    assert d.verdict is Verdict.REFUTED


def test_negation_flips_refuted(gate):
    d = gate.decide("not OverSpeed(T1)")
    assert d.verdict is Verdict.ENTAILED


def test_negation_keeps_unknown(gate):
    d = gate.decide("not OverSpeed(T9)")
    assert d.verdict is Verdict.UNKNOWN


# ---------------------------------------------------------------- 视图裁剪

def test_as_of_hides_future_fact(compiled, rules):
    s = FactStore()
    s.add(_fact("HasTrainSpeed(T5, 150)", t_obs=200.0, t_recv=200.0))
    s.add(_fact("Occupies(T5, BC)", t_obs=0.0))
    s.add(_fact("SectionSpeedLimit(BC, 120)", t_obs=0.0))
    g = Gate(s, rules, compiled.ontology)
    assert g.decide("HasTrainSpeed(T5, 150)", as_of=100.0).verdict is Verdict.UNKNOWN
    assert g.decide("HasTrainSpeed(T5, 150)", as_of=300.0).verdict is Verdict.ENTAILED


def test_as_of_diagnostic_is_time(compiled, rules):
    s = FactStore()
    s.add(_fact("HasTrainSpeed(T5, 150)", t_obs=200.0))
    s.add(_fact("Occupies(T5, BC)", t_obs=0.0))
    s.add(_fact("SectionSpeedLimit(BC, 120)", t_obs=0.0))
    g = Gate(s, rules, compiled.ontology)
    d = g.decide("OverSpeed(T5)", as_of=100.0)
    assert d.verdict is Verdict.UNKNOWN
    assert d.codes == ("time",)
    assert d.findings[0].detail["facts_visible"] == 0


def test_as_of_cascade_removes_derived(compiled, rules):
    """前提被裁掉，派生结论也不能留在视图里。"""
    s = FactStore()
    s.add(_fact("HasTrainSpeed(T5, 150)", t_obs=200.0))
    s.add(_fact("Occupies(T5, BC)", t_obs=0.0))
    s.add(_fact("SectionSpeedLimit(BC, 120)", t_obs=0.0))
    from tfm.reasoning import forward_chain
    forward_chain(s, rules, t=0.0)
    assert any(f.text == "OverSpeed(T5)" for f in s.facts())
    g = Gate(s, rules, compiled.ontology)
    view = g._view(100.0)
    assert not any(f.text == "OverSpeed(T5)" for f in view.store.facts())


# ---------------------------------------------------------------- 预算

def test_budget_timeout(store, rules, compiled):
    g = Gate(store, rules, compiled.ontology, budget=Budget(steps=0))
    d = g.decide("OverSpeed(T2)")
    assert d.verdict is Verdict.TIMEOUT
    assert d.codes == ("timeout",)


def test_budget_unlimited_does_not_timeout(store, rules, compiled):
    g = Gate(store, rules, compiled.ontology, budget=Budget(steps=None, seconds=None))
    assert g.decide("OverSpeed(T2)").verdict is Verdict.ENTAILED


# ---------------------------------------------------------------- 契约性质

def test_unknown_always_has_diagnostic(gate):
    for q in ["OverSpeed(T9)", "HasTrainSpeed(T9, 100)"]:
        d = gate.decide(q)
        if d.verdict is Verdict.UNKNOWN:
            assert d.codes, f"{q} 的 UNKNOWN 没有归因"


def test_entailed_has_no_diagnostic(gate):
    for q in ["HasTrainSpeed(T1, 118)", "OverSpeed(T2)", "Occupies(T1, BC)"]:
        assert gate.decide(q).codes == ()


def test_codes_subset_of_contract(gate):
    from bench.schema import DIAGNOSTICS
    for q in ["HasTrainSpeed(T1, 118)", "HasTrainSpeed(T1, 126)", "OverSpeed(T1)", "OverSpeed(T9)",
              "NoSuchPredicate(T1)", "not OverSpeed(T2)"]:
        assert set(gate.decide(q).codes) <= set(DIAGNOSTICS)


def test_deterministic(gate):
    a = gate.decide("OverSpeed(T1)")
    b = gate.decide("OverSpeed(T1)")
    assert a.verdict is b.verdict and a.codes == b.codes and a.reason == b.reason


def test_to_pred_shape(gate):
    p = gate.decide("OverSpeed(T1)").to_pred("S-X")
    assert p["sample_id"] == "S-X"
    assert p["verdict"] == "REFUTED"
    assert p["diagnostics"] == ["rule"]


def test_prove_without_budget_unchanged(store, rules):
    """`prove()` 不传 budget 时行为必须与 P2 完全一致。"""
    from tfm.reasoning import prove
    goal = parse("fact OverSpeed(T2);")[0].atom
    assert prove(store, rules, goal).success is True


# ---------------------------------------------------------------- 嵌套语句（N2 修的缺陷）

def test_nested_rules_are_collected(compiled):
    rs, _ = RuleStore.from_statements(compiled.statements)
    assert len(rs) == 1, "写在 module 里的规则一度被静默丢弃"


def test_nested_facts_are_collected(compiled):
    store = FactStore.load(compiled.statements)
    texts = {f.text for f in store.facts()}
    assert "HasTrainSpeed(T2, 130)" in texts


def test_class_members_are_not_facts(compiled):
    """类体里的裸原子是声明，不是断言——以前下钻时会被当成事实收进来。"""
    store = FactStore.load(compiled.statements)
    texts = {f.text for f in store.facts()}
    assert "HasTrainSpeed(Train, Float)" not in texts
    assert "OverSpeed(Train)" not in texts
