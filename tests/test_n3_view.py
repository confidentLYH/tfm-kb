"""N3 契约测试：双时间、主体知识视图、以及 bench B3+B4 的端到端判定。"""

from __future__ import annotations

import pytest

from bench import gate_runner, schema
from tfm.gate import Gate, Verdict
from tfm.knowledge.facts import Fact, FactStore
from tfm.knowledge.rules import RuleStore
from tfm.knowledge.view import knowledge_view
from tfm.tsrl import compile_source, parse

SRC = """
module Rail {
  class TrackSegment { State(TrackSegment, String); };
  class Train { HasTrainSpeed(Train, Float); };
  class Track { SectionSpeedLimit(Track, Float); };
  relation Occupies(Train, Track);
  rule OverSpeed(t) :- HasTrainSpeed(t, s), Occupies(t, tr), SectionSpeedLimit(tr, l), s > l;
}
functional State(TrackSegment, String);
functional HasTrainSpeed(Train, Float);
"""


@pytest.fixture(scope="module")
def compiled():
    res = compile_source(SRC)
    assert res.ok, [str(d) for d in res.errors()]
    return res


def _fact(text: str, **kw) -> Fact:
    atom = parse(f"fact {text};")[0].atom
    return Fact.from_ast(atom, **kw)


# ---------------------------------------------------------------- 时间维度

def test_future_knowledge_is_hidden():
    s = FactStore()
    s.add(_fact('State(Section_BC, "closed")', agent="D", t_valid=(0.0, 180.0), t_known=30.0))
    view = knowledge_view(s, agent="D", as_of=20.0)
    assert len(view.store) == 0
    assert view.reason_for("State") == "time"


def test_known_after_t_known_is_visible():
    s = FactStore()
    s.add(_fact('State(Section_BC, "closed")', agent="D", t_valid=(0.0, 180.0), t_known=30.0))
    view = knowledge_view(s, agent="D", as_of=35.0)
    assert len(view.store) == 1


def test_expired_validity_is_hidden():
    s = FactStore()
    s.add(_fact('State(Section_BC, "closed")', agent="D", t_valid=(0.0, 180.0), t_known=30.0))
    view = knowledge_view(s, agent="D", as_of=185.0)
    assert len(view.store) == 0
    assert "有效区间" in view.notes_for("State")[0]


def test_two_records_do_not_dedupe():
    """同一文本、不同主体的两条事实必须共存，否则主体知识塌成一条。"""
    s = FactStore()
    s.add(_fact('State(Section_BC, "closed")', agent="D", t_valid=(0.0, 180.0), t_known=30.0))
    s.add(_fact('State(Section_BC, "closed")', agent="E", t_valid=(0.0, 180.0), t_known=40.0))
    assert len(s) == 2
    assert len(knowledge_view(s, agent="D", as_of=35.0).store) == 1
    assert len(knowledge_view(s, agent="E", as_of=35.0).store) == 0


# ---------------------------------------------------------------- 主体维度

def test_foreign_agent_fact_is_permission_denied():
    s = FactStore()
    s.add(_fact('State(Section_BC, "closed")', agent="admin", t_valid=(0.0, 180.0), t_known=5.0))
    view = knowledge_view(s, agent="D", as_of=35.0)
    assert len(view.store) == 0
    assert view.reason_for("State") == "permission"


def test_public_fact_visible_to_everyone():
    s = FactStore()
    s.add(_fact("SectionSpeedLimit(Section_BC, 120)"))
    for agent in ("D", "admin", None):
        assert len(knowledge_view(s, agent=agent, as_of=999.0).store) == 1


# ---------------------------------------------------------------- 级联

def test_hidden_premise_removes_derivation(compiled):
    s = FactStore()
    s.add(_fact("HasTrainSpeed(T1, 150)", agent="admin", t_known=5.0))
    s.add(_fact("Occupies(T1, Section_BC)"))
    s.add(_fact("SectionSpeedLimit(Section_BC, 120)"))
    rules, _ = RuleStore.from_statements(compiled.statements)
    from tfm.reasoning import forward_chain
    forward_chain(s, rules)
    assert any(f.text == "OverSpeed(T1)" for f in s.facts())

    view = knowledge_view(s, agent="D", as_of=50.0)
    assert not any(f.text == "OverSpeed(T1)" for f in view.store.facts())
    assert view.reason_for("OverSpeed") == "permission"


# ---------------------------------------------------------------- 守门器集成

def test_gate_reports_permission(compiled):
    s = FactStore()
    s.add(_fact('State(Section_BC, "closed")', agent="admin", t_valid=(0.0, 180.0), t_known=5.0))
    rules, _ = RuleStore.from_statements(compiled.statements)
    d = Gate(s, rules, compiled.ontology).decide(
        'State(Section_BC, "closed")', as_of=35.0, agent="D")
    assert d.verdict is Verdict.UNKNOWN
    assert d.codes == ("permission",)


def test_gate_agent_none_sees_only_public(compiled):
    s = FactStore()
    s.add(_fact('State(Section_BC, "closed")', agent="D", t_valid=(0.0, 180.0), t_known=1.0))
    rules, _ = RuleStore.from_statements(compiled.statements)
    d = Gate(s, rules, compiled.ontology).decide('State(Section_BC, "closed")', as_of=35.0)
    assert d.verdict is Verdict.UNKNOWN
    assert d.codes == ("permission",)


# ---------------------------------------------------------------- 端到端（bench B3+B4）

@pytest.fixture(scope="module")
def preds():
    return {p["sample_id"]: p for p in gate_runner.collect()}


def test_end_to_end_covers_30(preds):
    assert len(preds) == 30


def test_end_to_end_matches_gold(preds):
    gold = schema.load_gold(gate_runner.HERE / "samples" / "gold.jsonl")
    bad = []
    for sid, p in preds.items():
        g = gold[sid]
        if p["verdict"] != g["gold_status"] or set(p["diagnostics"]) != set(g["gold_diagnostics"]):
            bad.append((sid, p["verdict"], g["gold_status"], p["diagnostics"],
                        g["gold_diagnostics"]))
    assert not bad, bad


def test_end_to_end_no_false_accept_on_unknown(preds):
    gold = schema.load_gold(gate_runner.HERE / "samples" / "gold.jsonl")
    bad = [sid for sid, p in preds.items()
           if gold[sid]["gold_status"] == "UNKNOWN" and p["verdict"] == "ENTAILED"]
    assert not bad
