"""增量更新与真值维护测试（§8.5）。"""

from __future__ import annotations

import pytest

from tfm.knowledge import Fact, FactStore, RuleStore
from tfm.reasoning import IncrementalEngine, affected_predicates, forward_chain
from tfm.tsrl import compile_source
from tfm.tsrl import ast as A

BASE = """
class Train { HasTrainSpeed(Train, Float); };
class Track { };
relation SpeedWarning(Train);
relation Alarm(Train);
relation OnTrack(Train, Track);
"""


def compile_to(src: str):
    res = compile_source(BASE + src)
    assert res.ok, [str(d) for d in res.check.diagnostics]
    rules, diags = RuleStore.from_statements(res.statements)
    assert not [d for d in diags if d.level == "error"], [str(d) for d in diags]
    return res, rules


def engine(src: str, facts: str = ""):
    res, rules = compile_to(src)
    store = FactStore()
    eng = IncrementalEngine(store, rules)
    if facts:
        eng.assert_source(compile_to(facts)[0].statements)
    return eng, store, rules


SPEED_RULE = "rule R1 SpeedWarning(t) :- HasTrainSpeed(t, v), v > 120;\n"
CHAIN_RULE = ("rule R1 SpeedWarning(t) :- HasTrainSpeed(t, v), v > 120;\n"
              "rule R2 Alarm(t) :- SpeedWarning(t);\n")


def keys_of(store, pred: str) -> list[str]:
    return [f.key for f in store.facts() if f.pred == pred]


# ---------------------------------------------------------------- 撤回
def test_retract_removes_dependent_conclusion():
    """这是 P2 初版的真缺陷：撤回观测后派生结论仍"成立"。"""
    eng, store, _ = engine(SPEED_RULE, "fact HasTrainSpeed(T1, 160);\n")
    assert store.has(A.Func("SpeedWarning", (A.Const("T1"),)))
    eng.retract(keys_of(store, "HasTrainSpeed")[0])
    assert not store.has(A.Func("SpeedWarning", (A.Const("T1"),)))
    assert store.facts() == []


def test_retract_cascades_two_levels():
    eng, store, _ = engine(CHAIN_RULE, "fact HasTrainSpeed(T1, 160);\n")
    assert store.has(A.Func("Alarm", (A.Const("T1"),)))
    eng.retract(keys_of(store, "HasTrainSpeed")[0])
    assert store.facts() == []          # SpeedWarning 与 Alarm 一起消失


def test_retract_keeps_other_subjects():
    eng, store, _ = engine(SPEED_RULE,
                           "fact HasTrainSpeed(T1, 160);\nfact HasTrainSpeed(T2, 90);\n")
    eng.retract(keys_of(store, "HasTrainSpeed")[0])       # 撤 T1
    assert not store.has(A.Func("SpeedWarning", (A.Const("T1"),)))
    assert [f.text for f in store.facts()] == ["HasTrainSpeed(T2, 90)"]


def test_multi_support_conclusion_survives():
    """两条规则都能推出同一结论：撤掉其中一条的依据，结论应当仍在。"""
    src = ("rule R1 SpeedWarning(t) :- HasTrainSpeed(t, v), v > 120;\n"
           "rule R2 SpeedWarning(t) :- OnTrack(t, k), HasTrainSpeed(t, v), v > 200;\n")
    eng, store, _ = engine(src, "fact HasTrainSpeed(T1, 260);\nfact OnTrack(T1, TrackA);\n")
    assert store.has(A.Func("SpeedWarning", (A.Const("T1"),)))
    # 撤掉 OnTrack，R2 失效；但 R1 仍以 260 > 120 支撑
    eng.retract(keys_of(store, "OnTrack")[0])
    assert store.has(A.Func("SpeedWarning", (A.Const("T1"),)))


def test_retract_unknown_key_is_noop():
    eng, store, _ = engine(SPEED_RULE, "fact HasTrainSpeed(T1, 160);\n")
    before = len(store)
    res = eng.retract("f999")
    assert res.removed == [] and len(store) == before


def test_retract_source_drops_whole_frame():
    eng, store, _ = engine(SPEED_RULE)
    eng.assert_source(compile_to("fact HasTrainSpeed(T1, 160);\nfact HasTrainSpeed(T2, 150);\n")[0].statements,
                      source="frame_7")
    assert len(store) == 4          # 2 条观测 + 2 条派生
    res = eng.retract_source("frame_7")
    assert store.facts() == [] and set(res.removed)


# ---------------------------------------------------------------- 增量断言
def test_incremental_assert_matches_full_closure():
    res, rules = compile_to(CHAIN_RULE)
    store = FactStore()
    eng = IncrementalEngine(store, rules)
    eng.assert_facts([Fact.from_ast(A.Func("HasTrainSpeed", (A.Const("T1"), A.Num(160, True))))])
    eng.assert_facts([Fact.from_ast(A.Func("HasTrainSpeed", (A.Const("T2"), A.Num(80, True))))])
    assert store.has(A.Func("Alarm", (A.Const("T1"),)))
    assert not store.has(A.Func("Alarm", (A.Const("T2"),)))
    assert eng.closure_equals_full()


def test_incremental_add_on_top_of_existing():
    eng, store, _ = engine(SPEED_RULE, "fact HasTrainSpeed(T1, 80);\n")
    assert not store.has(A.Func("SpeedWarning", (A.Const("T1"),)))
    eng.assert_facts([Fact.from_ast(A.Func("HasTrainSpeed", (A.Const("T2"), A.Num(200, True))))])
    assert store.has(A.Func("SpeedWarning", (A.Const("T2"),)))
    assert eng.closure_equals_full()


def test_no_rules_assert_is_cheap_noop():
    _, rules = compile_to("")
    store = FactStore()
    eng = IncrementalEngine(store, rules)
    res = eng.assert_facts([Fact.from_ast(A.Func("HasTrainSpeed", (A.Const("T1"), A.Num(1, True))))])
    assert res.added == [] and len(store) == 1


# ---------------------------------------------------------------- 依赖分析
def test_affected_predicates_reverse_closure():
    _, rules = compile_to(CHAIN_RULE)
    aff = affected_predicates(rules, {"HasTrainSpeed"})
    assert aff == {"SpeedWarning", "Alarm"}
    assert affected_predicates(rules, {"Nonexistent"}) == set()


def test_delta_result_payload():
    eng, store, _ = engine(SPEED_RULE, "fact HasTrainSpeed(T1, 160);\n")
    res = eng.retract(keys_of(store, "HasTrainSpeed")[0])
    assert res.removed and res.changed
    assert res.to_dict()["removed"] == res.removed
