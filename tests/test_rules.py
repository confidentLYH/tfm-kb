"""规则库测试（M06）：五要素解析、RuleID 唯一、变量安全、优先级排序、八类分类。"""

from __future__ import annotations

import pytest

from tfm.knowledge import RULE_CATEGORIES, RuleSpec, RuleStore
from tfm.tsrl import compile_source, parse
from tfm.tsrl import ast as A

BASE = """
class Train { HasTrainSpeed(Train, Float); };
"""


def rules_from(src: str):
    res = compile_source(src)
    store, diags = RuleStore.from_statements(res.statements)
    return store, diags, res


def test_rule_metadata_parsed():
    src = BASE + 'rule R1 <状态识别规则> TrainOverSpeed(v) :- HasTrainSpeed(v, s), s > 120 priority 5 category 状态识别;'
    store, diags, res = rules_from(src)
    spec = store.get("R1")
    assert spec is not None
    assert spec.name == "状态识别规则"
    assert spec.priority == 5
    assert spec.category == "state"          # 中文分类名被映射为内部标识
    assert spec.specificity == 2
    assert diags == []


def test_rule_without_metadata_gets_auto_id():
    store, diags, _ = rules_from(BASE + "rule TrainOverSpeed(v) :- HasTrainSpeed(v, s), s > 120;")
    assert [s.rule_id for s in store.rules()] == ["R1"]
    assert diags == []


def test_negative_priority():
    store, _, _ = rules_from(BASE + "rule R9 Odd(v) :- HasTrainSpeed(v, s) priority -3;")
    assert store.get("R9").priority == -3


def test_duplicate_rule_id_rejected():
    src = BASE + (
        "rule R1 A(v) :- HasTrainSpeed(v, s);\n"
        "rule R1 B(v) :- HasTrainSpeed(v, s);\n"
    )
    store, diags, _ = rules_from(src)
    assert "R1101" in [d.code for d in diags]
    assert len(store) == 1


def test_unsafe_head_variable_rejected():
    store, diags, _ = rules_from(BASE + "rule R1 A(v) :- HasTrainSpeed(Train_T1, s);")
    assert "R1201" in [d.code for d in diags]
    assert len(store) == 0


def test_unsafe_negation_rejected():
    store, diags, _ = rules_from(BASE + "rule R1 A(v) :- HasTrainSpeed(Train_T1, s), not HasTrainSpeed(v, s2);")
    assert "R1202" in [d.code for d in diags]


def test_unknown_category_is_warning_not_error():
    store, diags, _ = rules_from(BASE + "rule R1 A(v) :- HasTrainSpeed(v, s) category weird;")
    assert "R2101" in [d.code for d in diags]
    assert all(d.level == "warning" for d in diags if d.code == "R2101")
    assert len(store) == 1


def test_order_by_priority_then_specificity_then_id():
    src = BASE + (
        "rule R3 Low(v) :- HasTrainSpeed(v, s) priority 1;\n"
        "rule R2 High(v) :- HasTrainSpeed(v, s) priority 9;\n"
        "rule R1 Mid(v) :- HasTrainSpeed(v, s), s > 100 priority 5;\n"
    )
    store, _, _ = rules_from(src)
    assert [s.rule_id for s in store.ordered()] == ["R2", "R1", "R3"]


def test_candidates_filter_by_head():
    src = BASE + (
        "rule R1 A(v) :- HasTrainSpeed(v, s);\n"
        "rule R2 B(v) :- HasTrainSpeed(v, s);\n"
    )
    store, _, _ = rules_from(src)
    assert [s.rule_id for s in store.candidates("A")] == ["R1"]
    assert store.candidates("Nope") == []


def test_all_eight_categories_supported():
    assert len(RULE_CATEGORIES) == 8
    for cn, ident in RULE_CATEGORIES.items():
        src = BASE + f"rule R1 A(v) :- HasTrainSpeed(v, s) category {cn};"
        store, diags, _ = rules_from(src)
        assert store.get("R1").category == ident
        assert "R2101" not in [d.code for d in diags]


def test_rulespec_from_ast_requires_rule():
    with pytest.raises(TypeError):
        RuleSpec.from_ast(parse("fact P(1);")[0])


def test_rule_roundtrip_preserves_metadata():
    from tfm.tsrl import program_to_text

    src = BASE + 'rule R1 <状态识别规则> TrainOverSpeed(v) :- HasTrainSpeed(v, s), s > 120 priority 5 category 状态识别;'
    stmts = parse(src)
    text = program_to_text(stmts)
    assert parse(text) == stmts
    rule = [s for s in stmts if isinstance(s, A.Rule)][0]
    assert (rule.rule_id, rule.rule_name, rule.priority) == ("R1", "状态识别规则", 5)
