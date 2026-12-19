"""冲突检测与消解测试（M08，§8.4）、审计日志测试（M09）。"""

from __future__ import annotations

import pytest

from tfm.knowledge import Fact, FactStore, RuleStore
from tfm.tsrl import compile_source
from tfm.tsrl import ast as A
from tfm.validation import AuditLog, detect_conflicts, resolve

SRC = """
class Train { functional OnTrack(Train, Track); HasTrainSpeed(Train, Float); };
class Track { };
class Signal { SignalColor(Signal, String); };
"""


def setup(extra_rules: str = "", facts: str = "", t_obs: dict | None = None):
    res = compile_source(SRC + extra_rules + facts)
    assert res.ok, [str(d) for d in res.check.diagnostics]
    store = FactStore()
    for st in res.statements:
        if isinstance(st, A.Fact):
            store.add(Fact.from_ast(st.atom, source="test", t_obs=(t_obs or {}).get(len(store))))
    rules, _ = RuleStore.from_statements(res.statements)
    return store, rules, res.ontology


def test_functional_conflict_detected():
    store, rules, onto = setup(facts=(
        "fact OnTrack(T1, Track_A);\n"
        "fact OnTrack(T1, Track_B);\n"))
    cs = detect_conflicts(store, onto)
    assert len(cs) == 1
    assert cs[0].kind == "functional" and cs[0].subject == "T1"
    assert set(cs[0].keys) == {"f1", "f2"}


def test_no_conflict_when_single_value():
    store, rules, onto = setup(facts="fact OnTrack(T1, Track_A);\n")
    assert detect_conflicts(store, onto) == []


def test_pattern_conflict_signal():
    store, rules, onto = setup(facts=(
        'fact SignalColor(Sig_1, "red");\n'
        'fact SignalColor(Sig_1, "green");\n'))
    cs = detect_conflicts(store, onto)
    assert any(c.kind == "pattern" and c.subject == "Sig_1" for c in cs)


def test_conflict_does_not_delete_facts():
    store, rules, onto = setup(facts=("fact OnTrack(T1, Track_A);\nfact OnTrack(T1, Track_B);\n"))
    before = len(store)
    cs = detect_conflicts(store, onto)
    resolve(cs, rules)
    assert len(store) == before        # 只标记，不删除（审计需要看到矛盾曾经存在）


def test_resolve_by_priority():
    src = (
        "class Train2 { HasTrainSpeed(Train2, Float); };\n"
        "rule RH High(T1) :- HasTrainSpeed(T1, 1) priority 9;\n"
        "rule RL Low(T2) :- HasTrainSpeed(T2, 1) priority 1;\n"
    )
    store, rules, onto = setup(src, facts="fact HasTrainSpeed(T1, 1);\n")
    # 人为构造一对由不同优先级规则导出、互斥的事实
    f_high = Fact(A.Func("Mode", (A.Const("T1"), A.Str("go"))), source="rule:RH",
                  kind="derived", rule_id="RH")
    f_low = Fact(A.Func("Mode", (A.Const("T1"), A.Str("stop"))), source="rule:RL",
                 kind="derived", rule_id="RL")
    k1, k2 = store.add(f_high), store.add(f_low)
    conflict = detect_conflicts(store, None)
    assert conflict == []
    # 手工构造冲突对象（同一主体两值，模式未登记）
    from tfm.validation.conflicts import Conflict
    c = Conflict(kind="manual", subject="T1", detail="模式冲突",
                 facts=(store.get(k1), store.get(k2)))
    res = resolve([c], rules)
    assert res[0].principle == "priority"
    assert res[0].winner.rule_id == "RH"


def test_resolve_by_recency():
    store, rules, onto = setup(facts=("fact OnTrack(T1, Track_A);\nfact OnTrack(T1, Track_B);\n"))
    # 重新入库，带不同时间戳
    s2 = FactStore()
    k_old = s2.add(Fact(A.Func("OnTrack", (A.Const("T1"), A.Const("Track_A"))),
                        source="s1", t_obs=1.0))
    k_new = s2.add(Fact(A.Func("OnTrack", (A.Const("T1"), A.Const("Track_B"))),
                        source="s2", t_obs=9.0))
    cs = detect_conflicts(s2, onto)
    res = resolve(cs, rules)
    assert res[0].principle == "recency"
    assert res[0].winner.key == k_new and res[0].losers[0].key == k_old


def test_unresolved_keeps_all_and_is_reported():
    s = FactStore()
    s.add(Fact(A.Func("OnTrack", (A.Const("T1"), A.Const("Track_A"))), source="a"))
    s.add(Fact(A.Func("OnTrack", (A.Const("T1"), A.Const("Track_B"))), source="b"))
    store, rules, onto = setup(facts="fact OnTrack(T1, Track_A);\n")
    cs = detect_conflicts(s, onto)
    res = resolve(cs, rules)
    assert res[0].principle == "unresolved"
    assert "人工" in res[0].note
    assert len(res[0].losers) == 1        # 只标记"待裁决"，不宣称谁对


def test_audit_chain_verify():
    log = AuditLog()
    log.append("derive", rule="R1", facts=["HasTrainSpeed(T1, 130)"], conclusion="Over(T1)")
    log.append("derive", rule="R2", facts=["Over(T1)"], conclusion="Alarm(T1)")
    ok, msg = log.verify()
    assert ok and "2" in msg


def test_audit_detects_tampering():
    log = AuditLog()
    log.append("a", x=1)
    log.append("b", x=2)
    log.records[0]["payload"]["x"] = 999        # 篡改历史
    ok, msg = log.verify()
    assert not ok and "篡改" in msg


def test_audit_writes_jsonl(tmp_path):
    p = tmp_path / "audit.jsonl"
    log = AuditLog(p)
    log.append("start", seed=1)
    lines = p.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1 and '"action": "start"' in lines[0]
