"""语义检查测试：诊断码 T1101–T1304 / W2101–W2103。

测试口径：每条用例只断言"该报的错确实报了、且码正确"，不追求错误条数完全固定，
以免无关的连带诊断让测试变脆。
"""

from __future__ import annotations

import pytest

from tfm.tsrl.ontology import from_source
from tfm.tsrl.parser import parse
from tfm.tsrl.semantics import check

BASE = """
class Vehicle { HasSpeed(Vehicle, Float); };
class Train(Vehicle) { HasTrainSpeed(Train, Float); TrainOverSpeed(v) :- HasTrainSpeed(v, s), s > 120; };
class Station { HasPlatforms(Station, Int); };
action LetHold(Train, String);
"""


def codes(src: str, base: str = BASE):
    onto, _ = from_source(base)
    res = check(parse(src), onto)
    return res, [d.code for d in res.errors], [d.code for d in res.warnings]


def test_clean_program_has_no_diagnostics():
    src = """
    fact HasTrainSpeed(Train_T001, 90.5);
    fact HasPlatforms(Station_S1, 4);
    ask TrainOverSpeed(Train_T001);
    """
    res, errs, warns = codes(src)
    assert errs == [] and warns == [] and res.ok


# ---------------------------------------------------------------- T11xx


def test_unknown_predicate():
    _, errs, _ = codes("fact OnTrack(Car1, T1);")
    assert "T1101" in errs


def test_unknown_function():
    _, errs, _ = codes("fact HasTrainSpeed(Train_T1, UnknownFn(3));")
    assert "T1102" in errs


def test_predicate_used_as_term():
    _, errs, _ = codes("fact HasTrainSpeed(Train_T1, IsTrain);")
    assert "T1103" in errs


def test_arity_mismatch():
    _, errs, _ = codes("fact HasTrainSpeed(Train_T1, 1, 2);")
    assert "T1202" in errs


def test_accessor_used_as_formula_is_t1103():
    """属性访问函词 `HasTrainSpeed(x)` 只能出现在项位置。"""
    _, errs, _ = codes("ask HasTrainSpeed(Train_T1);")
    assert "T1103" in errs


def test_argument_type_mismatch():
    _, errs, _ = codes('fact HasTrainSpeed("T1", 90);')
    assert "T1201" in errs


def test_entity_class_membership_deferred_to_grounding():
    """P1 静态阶段不知道 Station_S1 属于哪个类，故不报类型错——这是刻意的口径，
    类属约束由 P2 的事实接地检查（见 docs/P1_GRAMMAR_DECISIONS.md D-07）。"""
    res, errs, _ = codes("fact HasTrainSpeed(Station_S1, 90);")
    assert errs == [] and res.ok


def test_numeric_widening_allowed():
    res, errs, _ = codes("fact HasSpeed(Vehicle_V1, 30);")   # int -> float 允许
    assert "T1201" not in errs and res.ok


def test_value_domain_violation():
    onto, _ = from_source(BASE.replace("HasTrainSpeed(Train, Float)", "HasTrainSpeed(Train, Float);"))
    onto = onto.with_domain("HasTrainSpeed", 2, {"min": 0, "max": 350})
    res = check(parse("fact HasTrainSpeed(Train_T1, 400);"), onto)
    assert "T1203" in [d.code for d in res.errors]


def test_variable_type_conflict():
    src = """
    fact HasTrainSpeed(Train_T1, 90);
    rule Bad(v) :- HasTrainSpeed(v, s), HasPlatforms(v, p);
    """
    _, errs, _ = codes(src)
    assert "T1301" in errs


# ---------------------------------------------------------------- T13xx


def test_head_variable_not_bound_in_body():
    _, errs, _ = codes("rule Bad(v) :- HasTrainSpeed(Train_T1, s);")
    assert "T1302" in errs


def test_negation_with_unbound_variable():
    _, errs, _ = codes("rule Bad(v) :- HasTrainSpeed(Train_T1, s), not HasPlatforms(v, p);")
    assert "T1303" in errs


def test_assignment_target_must_be_variable():
    _, errs, _ = codes("1 = 2;")
    assert "T1304" in errs


def test_entity_is_alias_allowed():
    res, errs, _ = codes("Train_T2 is Train_T1;")
    assert errs == [] and res.ok


# ---------------------------------------------------------------- W21xx


def test_let_unknown_action_is_warning():
    res, errs, warns = codes('let LetHold(Train_T1, "hold");')
    assert errs == [] and warns == []


def test_let_unregistered_verb_is_warning():
    res, errs, warns = codes('let LetUnknown(Train_T1);')
    assert errs == [] and "W2101" in warns


def test_kbop_with_unbound_variable_is_warning():
    res, errs, warns = codes("asserta(HasTrainSpeed(Train_T1, s));")
    assert errs == [] and "W2102" in warns


def test_select_unknown_predicate_is_warning():
    res, errs, warns = codes("select(NoSuchPred);")
    assert errs == [] and "W2103" in warns


# ---------------------------------------------------------------- 规则语义


def test_rule_body_checked_before_head():
    """规则头推断的类型不得反向污染体：Train 规则体、Entity 结论。"""
    res, errs, _ = codes("rule AnyVehicle(v) :- HasSpeed(v, s);")
    assert errs == [] and res.ok


def test_ground_rule_ok():
    res, errs, _ = codes("rule OverSpeed :- HasTrainSpeed(Train_T1, 130);")
    assert errs == [] and res.ok


def test_ask_and_tell_checked():
    _, errs, _ = codes("ask Unknown(X);")
    assert "T1101" in errs
    _, errs2, _ = codes('tell HasTrainSpeed("bad", 1);')
    assert "T1201" in errs2


@pytest.mark.parametrize("src", [
    "fact HasTrainSpeed(Train_T1, [1, 2]);",     # 表不是 Float
    "fact HasTrainSpeed(Train_T1, {a: 1});",     # 字典不是 Float
])
def test_container_literals_type_checked(src: str):
    _, errs, _ = codes(src)
    assert "T1201" in errs
