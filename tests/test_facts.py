"""事实库测试（M05）：地面性、幂等、索引匹配、时间切片、撤回、快照隔离。"""

from __future__ import annotations

import pytest

from tfm.knowledge import Fact, FactStore
from tfm.tsrl import ast as A


def atom(pred: str, *args) -> A.Func:
    terms = []
    for a in args:
        if isinstance(a, (int, float)):
            terms.append(A.Num(a, isinstance(a, int)))
        elif isinstance(a, str) and a[:1].isupper():
            terms.append(A.Const(a))
        else:
            terms.append(A.Str(str(a)))
    return A.Func(pred, tuple(terms))


@pytest.fixture()
def store() -> FactStore:
    s = FactStore()
    s.add(Fact.from_ast(atom("HasSpeed", "Car1", 30), source="sensor_A", t_obs=10.0))
    s.add(Fact.from_ast(atom("HasSpeed", "Car2", 45), source="sensor_A", t_obs=10.0))
    s.add(Fact.from_ast(atom("On", "Car1", "Road_A"), source="map"))
    return s


def test_add_and_len(store: FactStore):
    assert len(store) == 3


def test_reject_non_ground():
    s = FactStore()
    with pytest.raises(ValueError):
        s.add(Fact(A.Func("HasSpeed", (A.Var("v"), A.Num(30, True)))))


def test_duplicate_is_idempotent(store: FactStore):
    k1 = store.add(Fact.from_ast(atom("HasSpeed", "Car1", 30), source="sensor_A", t_obs=10.0))
    assert len(store) == 3
    assert k1 == "f1"


def test_same_atom_different_source_is_kept():
    """同一事实来自两个来源时都保留：溯源需要知道"谁说过"，冲突消解也依赖来源。"""
    s = FactStore()
    s.add(Fact.from_ast(atom("HasSpeed", "Car1", 30), source="sensor_A", t_obs=1.0))
    s.add(Fact.from_ast(atom("HasSpeed", "Car1", 30), source="v2x", t_obs=1.0))
    assert len(s) == 2


def test_match_with_variable(store: FactStore):
    hits = store.match(A.Func("HasSpeed", (A.Var("v"), A.Var("s"))))
    assert len(hits) == 2
    assert {b["v"].name for _, b in hits} == {"Car1", "Car2"}


def test_match_with_bound_constant(store: FactStore):
    hits = store.match(A.Func("HasSpeed", (A.Const("Car1"), A.Var("s"))))
    assert len(hits) == 1
    assert hits[0][0].atom.args[1].value == 30


def test_match_indexed_by_arity(store: FactStore):
    assert store.match(A.Func("HasSpeed", (A.Var("v"),))) == []


def test_as_of_time_slice():
    s = FactStore()
    s.add(Fact.from_ast(atom("HasSpeed", "Car1", 20), t_obs=5.0, source="s"))
    s.add(Fact.from_ast(atom("HasSpeed", "Car1", 30), t_obs=15.0, source="s"))
    assert len(s.match(A.Func("HasSpeed", (A.Var("v"), A.Var("x"))), as_of=10.0)) == 1
    assert len(s.match(A.Func("HasSpeed", (A.Var("v"), A.Var("x"))), as_of=20.0)) == 2


def test_timeless_fact_always_visible():
    s = FactStore()
    s.add(Fact.from_ast(atom("On", "Car1", "Road_A")))       # t_obs=None
    assert len(s.match(A.Func("On", (A.Var("v"), A.Var("r"))), as_of=0.0)) == 1


def test_retract_and_retract_source(store: FactStore):
    assert store.retract("f3") is True
    assert len(store) == 2
    assert store.retract("f3") is False
    assert store.retract_source("sensor_A") == 2
    assert len(store) == 0


def test_snapshot_is_independent(store: FactStore):
    snap = store.snapshot()
    snap.add(Fact.from_ast(atom("On", "Car9", "Road_B")))
    assert len(snap) == 4 and len(store) == 3


def test_has_checks_ground_atom(store: FactStore):
    assert store.has(atom("HasSpeed", "Car1", 30))
    assert not store.has(atom("HasSpeed", "Car1", 31))


def test_fact_carries_derivation_fields():
    f = Fact(A.Func("OverSpeed", (A.Const("Car1"),)), source="rule:R1", kind="derived",
             rule_id="R1", premises=("f1", "f2"), evidence="msg:42", confidence=0.9)
    assert f.pred == "OverSpeed" and f.arity == 1 and f.is_ground
    assert f.rule_id == "R1" and f.premises == ("f1", "f2")


def test_text_is_stable():
    assert Fact.from_ast(atom("HasSpeed", "Car1", 30)).text == "HasSpeed(Car1, 30)"


def test_load_skips_declarations():
    """回归：`relation/action/fun/functional` 声明在 AST 里也是 Fact 节点，但不得进事实库。

    曾经因此把 `relation RouteConflict(Train, Train, Track);` 当成一条"所有列车都在冲突"的事实，
    推理结论里凭空冒出 `TransferTo(Train, TrackC)`。
    """
    from tfm.tsrl import compile_source

    res = compile_source(
        "class Train { functional OnTrack(Train, Track); };\n"
        "class Track { };\n"
        "relation RouteConflict(Train, Train, Track);\n"
        "action Brake(Train);\n"
        "relation HasSpeed(Train, Float);\n"
        "fact RouteConflict(Train_A, Train_B, Track_1);\n"
    )
    assert res.ok, [str(d) for d in res.check.diagnostics]
    store = FactStore.load(res.statements, source="sensor")
    assert [f.text for f in store.facts()] == ["RouteConflict(Train_A, Train_B, Track_1)"]


def test_snapshot_keeps_dedup_and_presence_indexes():
    s = FactStore()
    s.add(Fact.from_ast(atom("HasSpeed", "Car1", 30), source="s1"))
    copy = s.snapshot()
    assert copy.has(atom("HasSpeed", "Car1", 30))
    assert copy.add(Fact.from_ast(atom("HasSpeed", "Car1", 30), source="s1")) == "f1"
    assert len(copy) == 1
