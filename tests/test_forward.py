"""前向链接测试（M07，§8.3.1 a）。"""

from __future__ import annotations

import pytest

from tfm.knowledge import Fact, FactStore, RuleStore
from tfm.reasoning import forward_chain
from tfm.tsrl import compile_source
from tfm.tsrl import ast as A

BASE = """
class Train { HasTrainSpeed(Train, Float); HasNext(Train, Train); };
"""


def build(src: str, facts_src: str):
    res = compile_source(BASE + src + facts_src)
    assert res.ok, [str(d) for d in res.check.diagnostics]
    store = FactStore()
    for st in res.statements:
        if isinstance(st, A.Fact):
            store.add(Fact.from_ast(st.atom, source="test"))
    rules, diags = RuleStore.from_statements(res.statements)
    assert not [d for d in diags if d.level == "error"], [str(d) for d in diags]
    return store, rules


def test_single_rule_derivation():
    store, rules = build(
        "rule R1 SpeedHigh(v) :- HasTrainSpeed(v, s), s > 120;",
        "fact HasTrainSpeed(T1, 130);\nfact HasTrainSpeed(T2, 100);\n")
    res = forward_chain(store, rules)
    assert [f.text for f in res.added] == ["SpeedHigh(T1)"]
    assert res.saturated and res.iterations == 2


def test_chained_derivation_three_layers():
    store, rules = build(
        "rule R1 A(v) :- HasTrainSpeed(v, s), s > 120;\n"
        "rule R2 B(v) :- A(v);\n"
        "rule R3 C(v) :- B(v);",
        "fact HasTrainSpeed(T1, 130);\n")
    res = forward_chain(store, rules)
    assert [f.text for f in res.added] == ["A(T1)", "B(T1)", "C(T1)"]
    # 半朴素求值：每层链式推进一步（A→B→C 各一轮），末轮确认不再新增\n    assert res.saturated and res.iterations <= 4


def test_derived_fact_has_provenance():
    store, rules = build(
        "rule R7 SpeedHigh(v) :- HasTrainSpeed(v, s), s > 120;",
        "fact HasTrainSpeed(T1, 130);\n")
    res = forward_chain(store, rules)
    f = res.added[0]
    assert f.kind == "derived" and f.rule_id == "R7"
    assert f.source == "rule:R7"
    assert len(f.premises) == 1 and store.get(f.premises[0]).text == "HasTrainSpeed(T1, 130)"


def test_transitive_closure_converges():
    store, rules = build(
        "rule R1 HasNext(x, z) :- HasNext(x, y), HasNext(y, z);",
        "fact HasNext(A1, B1);\nfact HasNext(B1, C1);\nfact HasNext(C1, D1);\n")
    res = forward_chain(store, rules)
    texts = {f.text for f in res.added}
    assert "HasNext(A1, C1)" in texts
    assert "HasNext(A1, D1)" in texts
    assert "HasNext(B1, D1)" in texts
    assert res.saturated


def test_no_duplicate_facts():
    store, rules = build(
        "rule R1 A(v) :- HasTrainSpeed(v, s);\nrule R2 A(v) :- HasTrainSpeed(v, s);",
        "fact HasTrainSpeed(T1, 1);\n")
    res = forward_chain(store, rules)
    assert [f.text for f in res.added].count("A(T1)") == 1


def test_existing_fact_not_rederived():
    store, rules = build(
        "rule R1 A(v) :- HasTrainSpeed(v, s);",
        "fact HasTrainSpeed(T1, 1);\nfact A(T1);\n")
    res = forward_chain(store, rules)
    assert res.added == []


def test_max_iter_reports_not_saturated():
    """构造一个需要多轮才收敛的链，限制迭代次数后必须承认"未收敛"。"""
    store, rules = build(
        "rule R1 HasNext(x, z) :- HasNext(x, y), HasNext(y, z);",
        "fact HasNext(A1, B1);\nfact HasNext(B1, C1);\nfact HasNext(C1, D1);\nfact HasNext(D1, E1);\n")
    res = forward_chain(store, rules, max_iter=1)
    assert res.saturated is False


def test_deterministic_across_runs():
    src = ("rule R2 A(v) :- HasTrainSpeed(v, s);\n"
           "rule R1 B(v) :- HasTrainSpeed(v, s);\n")
    facts = "fact HasTrainSpeed(T1, 1);\nfact HasTrainSpeed(T2, 2);\n"
    store1, rules1 = build(src, facts)
    store2, rules2 = build(src, facts)
    a = [f.text for f in forward_chain(store1, rules1).added]
    b = [f.text for f in forward_chain(store2, rules2).added]
    # 次序由规则排序决定（R1 在 R2 前），两次运行必须完全一致\n    assert a == b == ["B(T1)", "B(T2)", "A(T1)", "A(T2)"]


def test_no_rules_returns_empty():
    store, rules = build("", "fact HasTrainSpeed(T1, 1);\n")
    res = forward_chain(store, rules)
    assert res.added == [] and res.saturated


def test_negation_blocks_derivation():
    store, rules = build(
        "rule R1 A(v) :- HasTrainSpeed(v, s), not HasNext(v, T9);",
        "fact HasTrainSpeed(T1, 1);\nfact HasNext(T1, T9);\nfact HasTrainSpeed(T2, 1);\n")
    res = forward_chain(store, rules)
    assert [f.text for f in res.added] == ["A(T2)"]
