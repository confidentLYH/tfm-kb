"""术语库（TBox）测试：类构造、继承、自动谓词与函词（标准 §6.2、§4.3）。"""

from __future__ import annotations

from tfm.tsrl import ast as A
from tfm.tsrl.ontology import Ontology, from_source, with_domain
from tfm.tsrl.parser import parse

from conftest import RAIL_SOURCE


def compile_rail() -> Ontology:
    onto, _ = from_source(RAIL_SOURCE)
    return onto


def test_classes_become_types():
    onto = compile_rail()
    assert onto.has_type("Vehicle") and onto.has_type("Train")
    assert not onto.type_of("Vehicle").builtin


def test_inheritance_chain():
    onto = compile_rail()
    assert onto.is_subtype("Train", "Vehicle")
    assert onto.is_subtype("Train", "Entity")
    assert onto.is_subtype("Train", "Train")
    assert not onto.is_subtype("Vehicle", "Train")
    assert onto.supertypes("Train") == ["Vehicle", "Entity", "Any"]


def test_auto_generated_category_predicate():
    onto = compile_rail()
    sig = onto.resolve("IsTrain", 1)
    assert sig is not None
    assert sig.params == ("Train",)
    assert sig.kind == "category"
    assert "自动生成" in sig.source


def test_attribute_signature_from_class_body():
    onto = compile_rail()
    sig = onto.resolve("HasTrainSpeed", 2)
    assert sig is not None
    assert sig.params == ("Train", "Float")
    assert sig.kind == "attribute"


def test_attribute_accessor_function():
    onto = compile_rail()
    fn = onto.resolve_func("HasTrainSpeed", 1)
    assert fn is not None and fn.ret == "Float"


def test_rule_head_declares_derived_predicate():
    onto = compile_rail()
    sig = onto.resolve("TrainOverSpeed", 1)
    assert sig is not None
    assert "规则结论" in sig.source


def test_action_declaration_kind():
    onto, _ = from_source('action LetHold(Train, String);')
    sig = onto.resolve("LetHold", 2)
    assert sig is not None and sig.kind == "action"


def test_relation_declaration_registered():
    onto, _ = from_source("relation Connects(Entity, Entity);")
    assert onto.resolve("Connects", 2) is not None


def test_value_domain_injection():
    onto = compile_rail()
    onto2 = with_domain(onto, "HasTrainSpeed", 2, {"min": 0, "max": 350, "unit": "km/h"})
    assert onto2.resolve("HasTrainSpeed", 2).domain == {"min": 0, "max": 350, "unit": "km/h"}
    assert onto.resolve("HasTrainSpeed", 2).domain is None   # 原对象未被改动


def test_builtin_predicates_present():
    onto = Ontology()
    assert onto.resolve("Member", 2) is not None
    assert onto.resolve("PropertyOf", 2) is not None
    assert onto.resolve("Subset", 2) is not None
    assert onto.resolve_func("TypeOf", 1).ret == "Class"


def test_summary_counts():
    onto = compile_rail()
    s = onto.summary()
    assert s["classes"] == ["Vehicle", "Train", "Station"]
    assert s["predicates"] >= 6


def test_compile_report_lists_signatures():
    onto, rep = from_source(RAIL_SOURCE)
    assert "IsTrain/1" in rep.signatures
    assert any("Train" == t for t in rep.types)


def test_nested_module_and_category_compiled():
    src = "module M { category C { class A { HasX(A, Float); }; } }"
    onto, rep = from_source(src)
    assert onto.has_type("A")
    assert onto.resolve("HasX", 2) is not None


def test_fun_declaration_creates_function():
    onto, _ = from_source("class V { fun SpeedRatio(v, s) = s / 100; };")
    fn = onto.resolve_func("SpeedRatio", 1)
    assert fn is not None and fn.ret == "Number"
