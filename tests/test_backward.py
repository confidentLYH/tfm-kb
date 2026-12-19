"""反向链接与解释测试（M07 §8.3.2、M09 §8.4 c）。"""

from __future__ import annotations

import pytest

from tfm.knowledge import Fact, FactStore, RuleStore
from tfm.reasoning import prove
from tfm.reasoning.explain import why, why_not
from tfm.tsrl import compile_source
from tfm.tsrl import ast as A

BASE = """
class Train { HasTrainSpeed(Train, Float); Limit(Train, Float); };
relation Blocked(Train);
"""


def setup(src: str, facts_src: str):
    res = compile_source(BASE + src + facts_src)
    assert res.ok, [str(d) for d in res.check.diagnostics]
    store = FactStore()
    for st in res.statements:
        if isinstance(st, A.Fact):
            store.add(Fact.from_ast(st.atom, source="sensor"))
    rules, diags = RuleStore.from_statements(res.statements)
    assert not [d for d in diags if d.level == "error"], [str(d) for d in diags]
    return store, rules


def goal(pred: str, *args):
    terms = tuple(A.Const(a) if isinstance(a, str) and a[:1].isupper()
                  else A.Num(a, isinstance(a, int)) if isinstance(a, (int, float))
                  else A.Str(a) for a in args)
    return A.Func(pred, terms)


def test_prove_from_fact():
    store, rules = setup("", "fact HasTrainSpeed(T1, 100);\n")
    res = prove(store, rules, goal("HasTrainSpeed", "T1", 100))
    assert res.success and res.steps[0]["kind"] == "fact"


def test_prove_from_rule():
    store, rules = setup("rule R1 Over(v) :- HasTrainSpeed(v, s), s > 120;\n",
                         "fact HasTrainSpeed(T1, 130);\n")
    res = prove(store, rules, goal("Over", "T1"))
    assert res.success
    assert res.steps[0]["rule_id"] == "R1"


def test_prove_chained_rules():
    store, rules = setup(
        "rule R1 Over(v) :- HasTrainSpeed(v, s), s > 120;\n"
        "rule R2 Alarm(v) :- Over(v);\n",
        "fact HasTrainSpeed(T1, 130);\n")
    res = prove(store, rules, goal("Alarm", "T1"))
    assert res.success
    kinds = [s.get("rule_id") for s in res.steps if s["kind"] == "rule"]
    assert "R2" in kinds


def test_prove_failure_reason_is_specific():
    store, rules = setup("rule R1 Over(v) :- HasTrainSpeed(v, s), s > 120;\n",
                         "fact HasTrainSpeed(T1, 100);\n")
    res = prove(store, rules, goal("Over", "T1"))
    assert not res.success
    assert res.reason and "无法证明" in res.reason


def test_cycle_is_blocked_not_hang():
    store, rules = setup("rule R1 A(v) :- HasTrainSpeed(v, s), B(v);\n"
                         "rule R2 B(v) :- A(v);\n",
                         "fact HasTrainSpeed(T1, 1);\n")
    res = prove(store, rules, goal("A", "T1"))
    assert res.success is False
    assert "循环" in res.reason or "无法证明" in res.reason


def test_depth_limit_respected():
    store, rules = setup("rule R1 Over(v) :- HasTrainSpeed(v, s), s > 1;\n",
                         "fact HasTrainSpeed(T1, 5);\n")
    res = prove(store, rules, goal("Over", "T1"), max_depth=0)
    assert not res.success and "深度" in res.reason


def test_negation_as_failure():
    store, rules = setup("rule R1 Safe(v) :- HasTrainSpeed(v, s), not Blocked(v);\n",
                         "fact HasTrainSpeed(T1, 10);\nfact HasTrainSpeed(T2, 10);\n"
                         "fact Blocked(T2);\n")
    assert prove(store, rules, goal("Safe", "T1")).success
    assert not prove(store, rules, goal("Safe", "T2")).success


def test_why_builds_evidence_tree():
    store, rules = setup("rule R1 Over(v) :- HasTrainSpeed(v, s), s > 120;\n",
                         "fact HasTrainSpeed(T1, 130);\n")
    from tfm.reasoning import forward_chain
    forward_chain(store, rules)
    tree = why(store, goal("Over", "T1"))
    assert tree["found"]
    node = tree["candidates"][0]
    assert node["rule_id"] == "R1"
    leaf = node["premises"][0]
    assert leaf["kind"] == "observed"
    assert leaf["source"] == "sensor" and leaf["premises"] == []


def test_why_missing_atom():
    store, rules = setup("", "fact HasTrainSpeed(T1, 100);\n")
    tree = why(store, goal("Nope", "T1"))
    assert tree["found"] is False and tree["candidates"] == []


def test_why_not_locates_blocker():
    store, rules = setup(
        "rule R1 Over(v) :- HasTrainSpeed(v, s), Limit(v, lim), s > lim;\n",
        "fact HasTrainSpeed(T1, 100);\nfact Limit(T1, 120);\n")
    res = why_not(store, rules, goal("Over", "T1"))
    assert res["satisfied"] is False
    attempt = res["attempts"][0]
    assert attempt["failed_at"] == "s > lim"


def test_why_not_reports_satisfied_when_derivable():
    store, rules = setup("rule R1 Over(v) :- HasTrainSpeed(v, s), s > 120;\n",
                         "fact HasTrainSpeed(T1, 130);\n")
    res = why_not(store, rules, goal("Over", "T1"))
    assert res["attempts"][0]["applicable"] is True


def test_fact_step_records_instantiated_goal():
    """回归：证据链里的"事实步骤"必须写实例化后的目标，不能写带变量的模式。"""
    store, rules = setup("rule R1 Over(v) :- HasTrainSpeed(v, s), s > 120;\n",
                         "fact HasTrainSpeed(T1, 130);\n")
    res = prove(store, rules, goal("Over", "T1"))
    assert res.success
    fact_steps = [s["goal"] for s in res.steps if s["kind"] == "fact"]
    assert fact_steps == ["HasTrainSpeed(T1, 130)"]
