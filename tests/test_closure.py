"""N27：限速来源封闭（D-35）的验收测试。

这组测试要钉住四件事：

1. 不传 `closed` → 行为与 N26 完全一致（默认关闭，不许偷偷假设）；
2. 传了 `closed` 且该谓词确实查不到 → 由 UNKNOWN 变 REFUTED，且结论里写明"用了封闭假设"；
3. "库里有、视图里被裁掉"**绝不能**被当成"不存在"（越权/未获知不许变确定性结论）；
4. 封闭声明本身走知识层：没有 `LimitsClosed(位置)` 就不启用，不能靠代码默认。

不允许出现"封闭假设让正例变错"的情形——所以正例（超速）也必须测。
"""

from __future__ import annotations

import pytest

from bench.ingest_runner import local_vocabulary
from tfm.gate import Gate, Verdict
from tfm.ingest.alignment import load_ledger
from tfm.knowledge.closure import (CLOSURE_PRED, DEFAULT_CLOSED, Closure,
                                   closed_predicates)
from tfm.knowledge.facts import Fact, FactStore
from tfm.knowledge.rules import RuleStore
from tfm.tsrl import compile_source, parse

#: 两类限速并存的模型：区段规则 + 列车规则。与 `test_chain.py` 的 SRC_BOTH 同构。
SRC_BOTH = """
module ClosedRail {
  class Train { HasTrainSpeed(Train, Float); Limit(Train, Float); };
  class Track { SectionSpeedLimit(Track, Float); };
  relation Occupies(Train, Track);
  rule SpeedWarning(t) :- HasTrainSpeed(t, s), Occupies(t, tr), SectionSpeedLimit(tr, l), s > l;
  rule SpeedWarning(t) :- HasTrainSpeed(t, s), Limit(t, l), s > l;
}
functional HasTrainSpeed(Train, Float);
"""


@pytest.fixture(scope="module")
def model():
    res = compile_source(SRC_BOTH)
    assert res.ok, [str(d) for d in res.errors()]
    rules, _ = RuleStore.from_statements(res.statements)
    return res, rules


def _fact(text: str, **kw) -> Fact:
    return Fact.from_ast(parse(f"fact {text};")[0].atom, **kw)


def _store(*texts: str, **kw) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(_fact(t, **kw))
    return s


def _decide(model, store, *, closed=None):
    res, rules = model
    gate = Gate(store, rules, res.ontology, closed=closed)
    return gate.decide("SpeedWarning(T1)")


# ---------------------------------------------------------------- 默认关闭

def test_default_is_open_world(model):
    """不传 closed：慢车 + 缺列车级限速 → 只能答 UNKNOWN（N26 的已知后果，不变）。"""
    store = _store("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
                   "SectionSpeedLimit(Section_BC, 120)")
    d = _decide(model, store)
    assert d.verdict is Verdict.UNKNOWN
    assert "evidence" in d.codes


def test_empty_closed_set_is_same_as_omitted(model):
    store = _store("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
                   "SectionSpeedLimit(Section_BC, 120)")
    assert _decide(model, store, closed=set()).verdict is Verdict.UNKNOWN


# ---------------------------------------------------------------- 封闭后可变反证

def test_closed_world_turns_unknown_into_refuted(model):
    store = _store("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
                   "SectionSpeedLimit(Section_BC, 120)")
    d = _decide(model, store, closed={"Limit"})
    assert d.verdict is Verdict.REFUTED
    detail = d.findings[0].detail
    assert detail.get("closed") == ["Limit"], detail
    assert "封闭假设" in d.reason


def test_closure_is_recorded_not_hidden(model):
    """封闭结论必须自证：诊断里带上用了哪些封闭谓词，报告才能解释这条 REFUTED。"""
    store = _store("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
                   "SectionSpeedLimit(Section_BC, 120)")
    d = _decide(model, store, closed={"Limit"})
    assert d.findings[0].code == "rule"          # 不新增诊断码（评测契约固定）
    assert d.findings[0].detail["closed"] == ["Limit"]


def test_closed_world_does_not_break_the_positive_case(model):
    """超速时仍由规则正常给出 ENTAILED，封闭假设不参与。"""
    store = _store("HasTrainSpeed(T1, 132)", "Occupies(T1, Section_BC)",
                   "SectionSpeedLimit(Section_BC, 120)")
    d = _decide(model, store, closed={"Limit"})
    assert d.verdict is Verdict.ENTAILED
    assert not any("closed" in f.detail for f in d.findings)


def test_closed_world_only_affects_declared_predicate(model):
    """声明封闭的是别的谓词，就不能拿它去否证缺 Limit 的路径。"""
    store = _store("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
                   "SectionSpeedLimit(Section_BC, 120)")
    assert _decide(model, store, closed={"SectionSpeedLimit"}).verdict is Verdict.UNKNOWN


def test_closed_world_does_not_close_a_gap_that_is_not_declared(model):
    """缺的是 Occupies（没声明封闭），就仍是 UNKNOWN——封闭不许掩盖真缺口。"""
    store = _store("HasTrainSpeed(T1, 100)", "SectionSpeedLimit(Section_BC, 120)")
    assert _decide(model, store, closed={"Limit"}).verdict is Verdict.UNKNOWN


# ---------------------------------------------------------------- 隐藏 ≠ 不存在

def test_hidden_facts_are_never_treated_as_absent(model):
    """库里有 Limit 事实、但 as_of 之前还不可知：不许按封闭否证。"""
    store = FactStore()
    store.add(_fact("HasTrainSpeed(T1, 100)", t_known=0.0))
    store.add(_fact("Occupies(T1, Section_BC)", t_known=0.0))
    store.add(_fact("SectionSpeedLimit(Section_BC, 120)", t_known=0.0))
    store.add(_fact("Limit(T1, 130)", t_known=999.0))     # 未来才知道

    res, rules = model
    gate = Gate(store, rules, res.ontology, closed={"Limit"})
    d = gate.decide("SpeedWarning(T1)", as_of=10.0)
    assert d.verdict is Verdict.UNKNOWN, d
    assert d.codes[0] in ("time", "evidence")


def test_permission_hidden_facts_are_not_absorbed(model):
    """越权看不到的 Limit，也不能被封闭假设吞掉。"""
    store = FactStore()
    store.add(_fact("HasTrainSpeed(T1, 100)", agent="A"))
    store.add(_fact("Occupies(T1, Section_BC)", agent="A"))
    store.add(_fact("SectionSpeedLimit(Section_BC, 120)", agent="A"))
    store.add(_fact("Limit(T1, 130)", agent="B"))          # 主体 B 才看得到

    res, rules = model
    gate = Gate(store, rules, res.ontology, closed={"Limit"})
    d = gate.decide("SpeedWarning(T1)", agent="A")
    assert d.verdict is Verdict.UNKNOWN, d


# ---------------------------------------------------------------- 知识层声明

def test_closure_absent_means_no_assumption():
    store = _store("Occupies(T1, Section_BC)")
    c = closed_predicates(store, section="Section_BC", train="T1")
    assert isinstance(c, Closure) and not c.ok
    assert c.closed == frozenset()
    assert c.as_kwargs() == {}
    assert "未声明" in c.reason


def test_closure_requires_the_train_to_occupy_the_section():
    store = _store("LimitsClosed(Section_BC)", "Occupies(T1, Section_XY)")
    c = closed_predicates(store, section="Section_BC", train="T1")
    assert not c.ok and c.closed == frozenset()
    assert "未占用" in c.reason


def test_closure_ok_path_yields_gate_kwargs():
    store = _store("LimitsClosed(Section_BC)", "Occupies(T1, Section_BC)")
    c = closed_predicates(store, section="Section_BC", train="T1")
    assert c.ok and c.closed == frozenset(DEFAULT_CLOSED)
    assert c.as_kwargs() == {"closed": {"Limit"}}
    assert "LimitsClosed(Section_BC)" in c.facts[0]


def test_closure_is_scoped_to_one_section():
    """别的位置没声明，就不能顺带封闭。"""
    store = _store("LimitsClosed(Section_BC)", "Occupies(T1, Section_XY)")
    assert closed_predicates(store, section="Section_XY", train="T1").ok is False


def test_knowledge_layer_drives_the_gate_end_to_end(model):
    """从库里的声明一路走到判定：同一条数据，声明前后结论不同。"""
    base = ["HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
            "SectionSpeedLimit(Section_BC, 120)"]
    before = _store(*base)
    assert _decide(model, before).verdict is Verdict.UNKNOWN

    after = _store(*base, "LimitsClosed(Section_BC)")
    c = closed_predicates(after, section="Section_BC", train="T1")
    assert _decide(model, after, **c.as_kwargs()).verdict is Verdict.REFUTED


def test_closure_predicate_is_a_control_predicate_not_a_domain_word():
    """`LimitsClosed` 是判定控制谓词，不进夹具本体、也不进 N11 对齐台账。

    这条测试把这个口径**固定下来**：若将来有人把它塞进夹具本体，
    下面的断言会红，提醒同步台账与 N11 报告，而不是悄悄多出一个未登记谓词。
    """
    assert CLOSURE_PRED not in local_vocabulary()
    assert CLOSURE_PRED not in {e.local for e in load_ledger()}
