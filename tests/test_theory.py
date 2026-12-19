"""N9 测试：三性质检验器本身必须可被反驳。

一条检验脚本最危险的状态不是"报错"，而是"永远通过"。
所以这里除了验证性质在样本上成立，还要**模拟泄漏、模拟误判、模拟漏检**，
证明检验器真的能抓到它们。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from tfm.gate import Gate
from tfm.knowledge.facts import Fact, FactStore
from tfm.knowledge.rules import RuleStore
from tfm.theory import properties as props
from tfm.theory import closure_trials, leakage_trials, safety_trials, summarize
from tfm.tsrl import compile_source, parse

KB = """
class Train { HasTrainSpeed(Train, Float); };
relation Limit(Train, Float);
relation SpeedWarning(Train);
relation Alarm(Train);
rule R1 <超速> SpeedWarning(t) :- HasTrainSpeed(t, v), Limit(t, l), v > l priority 5;
rule R2 <告警> Alarm(t) :- SpeedWarning(t) priority 4;
"""


def _fact(text: str, **kw) -> Fact:
    return Fact.from_ast(parse(f"fact {text};")[0].atom, **kw)


def _kb():
    res = compile_source(KB)
    rules, _ = RuleStore.from_statements(res.statements)
    return res, rules


def _bitemporal_store() -> FactStore:
    s = FactStore()
    s.add(_fact("HasTrainSpeed(T1, 132.0)", t_known=100.0))
    s.add(_fact("Limit(T1, 120.0)", t_known=0.0))
    return s


class TestLeakage:
    def test_no_leak_on_synthetic_case(self):
        res, rules = _kb()
        trials = leakage_trials(_bitemporal_store(), rules, res.ontology,
                                "SpeedWarning(T1)", agent=None, as_of=20.0)
        assert all(t.ok for t in trials)
        names = " ".join(t.name for t in trials)
        assert "抹掉" in names and "改动" in names and "追加" in names

    def test_case_actually_discriminates(self):
        """用例本身必须能区分"过去"和"现在"，否则"扰动没变"没有意义。"""
        res, rules = _kb()
        g = Gate(_bitemporal_store(), rules, res.ontology)
        assert g.decide("SpeedWarning(T1)", as_of=20.0).verdict.value == "UNKNOWN"
        assert g.decide("SpeedWarning(T1)", as_of=110.0).verdict.value == "ENTAILED"

    def test_checker_catches_a_leaky_gate(self, monkeypatch):
        """模拟一个"不看 t_known"的守门器，检验器必须报失败。"""

        class LeakyGate:
            def __init__(self, store, *a, **k):
                self.store = store

            def decide(self, goal, *, as_of=None, agent=None):
                has = any("HasTrainSpeed(T1" in f.text for f in self.store.facts())
                return SimpleNamespace(verdict=SimpleNamespace(
                    value="ENTAILED" if has else "UNKNOWN"))

        monkeypatch.setattr(props, "Gate", LeakyGate)
        res, rules = _kb()
        trials = leakage_trials(_bitemporal_store(), rules, res.ontology,
                                "SpeedWarning(T1)", agent=None, as_of=20.0)
        assert any(not t.ok for t in trials), "泄漏必须被报出来"

    def test_bump_value_reaches_numeric_ast_nodes(self):
        f = _fact("HasTrainSpeed(T1, 132.0)", t_known=100.0)
        bumped = props._bump_value(f, 1.0)
        assert bumped is not None
        assert bumped.text != f.text and "133" in bumped.text


class TestClosure:
    def _store(self) -> FactStore:
        s = FactStore()
        s.add(_fact("HasTrainSpeed(T1, 132.0)"))
        s.add(_fact("Limit(T1, 120.0)"))
        return s

    def test_properties_hold_on_small_horn_kb(self):
        _, rules = _kb()
        extra = [_fact("HasTrainSpeed(T3, 140.0)"), _fact("Limit(T3, 90.0)")]
        trials = closure_trials(self._store(), rules, extra=extra)
        bad = [t for t in trials if not t.ok]
        assert not bad, [(t.name, t.detail) for t in bad]

    def test_two_hop_chain_is_closed(self):
        _, rules = _kb()
        s = self._store()
        from tfm.reasoning import forward_chain

        forward_chain(s, rules)
        texts = {f.text for f in s.facts()}
        assert "SpeedWarning(T1)" in texts and "Alarm(T1)" in texts

    def test_orphan_premise_is_flagged(self):
        """伪造一条前件缺失的派生事实，可追溯性检查必须失败。"""
        _, rules = _kb()
        s = self._store()
        s.add(Fact(atom=parse("fact Alarm(T1);")[0].atom, kind="derived",
                   premises=("nope",), rule_id="R2"))
        trials = closure_trials(s, rules)
        trace = [t for t in trials if "可追溯" in t.name][0]
        assert not trace.ok and "nope" in trace.detail


class TestSafety:
    POOL = [("T1", 2.0, 4.0), ("T2", 3.0, 6.0), ("T3", 5.0, 7.0)]

    def test_paths_are_composable_and_agree_with_oracle(self):
        trials = safety_trials(capacity=1, pool=self.POOL, depth=3)
        assert all(t.ok for t in trials)
        assert "27 条路径" in trials[0].detail

    def test_detects_a_checker_that_never_reports(self, monkeypatch):
        """把检查器换成"永远说合规"，漏检必须被抓到。"""
        monkeypatch.setattr(props, "check_text",
                            lambda text: SimpleNamespace(status="ENTAILED"))
        trials = safety_trials(capacity=1, pool=self.POOL, depth=3)
        assert any(not t.ok for t in trials)

    def test_duplicate_train_names_are_not_counted_twice(self):
        """同名列车重复占用应被合并（N8 语义），检验器不能把它当两条。"""
        trials = safety_trials(capacity=1, pool=[("T1", 2.0, 4.0)], depth=2)
        assert all(t.ok for t in trials)


class TestSummarize:
    def test_counts_failures(self):
        got = summarize([props.Trial("a", True), props.Trial("b", False, "x")])
        assert got["total"] == 2 and got["failed"] == 1
        assert got["failures"] == ["b: x"]
