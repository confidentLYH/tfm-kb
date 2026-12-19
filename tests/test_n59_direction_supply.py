"""N59（D-74）：方向能补了——补的是**事实**，不是一句话。

N58 把「缺哪一格」说清了，但那句话后面接着的是 `needs_library` 拒收：问了又不听。
本轮开一条新通道：把回答落成 `Travels/3` 事实，在**会话快照**上重判。

本文件钉七件事：
1. 分类：`direction` 在 `SUPPLIABLE_FACT`，不在 `SUPPLIABLE`、不在 `NEEDS_LIBRARY`；
2. 词表窄：只认 6 个写法，整句（「T2 是上行」）照旧拒收；
3. 补进去的东西**真的参与计算**——同一组数据，答上行超容量、答下行不超；
4. 事实只活在会话：调用方的库一个字都不变；
5. 冲突不覆盖、写坏可替换、同值不重复加；
6. `turns` 里留下可回放的记录；
7. 题库两题（`dir-cap-03/04`）都能收敛。
"""

from __future__ import annotations

import importlib

import pytest

from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.dialog import (NEEDS_LIBRARY, SUPPLIABLE, SUPPLIABLE_FACT, ClarifySession,
                            SupplyRejected, can_supply)
from tfm.tsrl import parse

BC = "Section_BC"
Q2 = "BC 区段容量 2，按方向计，是否超容量？"
Q1 = "BC 区段容量 1，按方向计，是否超容量？"

#: T1 上行、T2 没有方向；两车占用 [0,10) 与 [5,15) 有重叠。
HALF = ('Travels(T1, Section_BC, "up")',
        "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)")


def _store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def _sess(question: str, *facts, store=None) -> ClarifySession:
    return ClarifySession(question, store=store if store is not None else _store(*facts))


# ------------------------------------------------------------ 1. 分类

class TestClassification:
    def test_direction_is_fact_suppliable(self):
        assert "direction" in SUPPLIABLE_FACT
        assert can_supply("direction") is True

    def test_it_is_not_a_statement_slot(self):
        """「追加一句话」那条通道仍然不收方向——两件事不能混。"""
        assert "direction" not in SUPPLIABLE

    def test_it_left_needs_library(self):
        assert "direction" not in NEEDS_LIBRARY

    def test_other_library_slots_still_refuse(self):
        # N70（D-85）：`occupancy` 已从 NEEDS_LIBRARY 移走——它现在走 `_supply_occupancy`
        # 收一条 `[起,止)` 窗。这里守住**其余**仍然拒收的那两格。
        assert can_supply("occupancy_end") is False
        assert can_supply("occupancy_fix") is False


# ------------------------------------------------------------ 2. 窄词表

class TestNarrowWordList:
    @pytest.mark.parametrize("raw,expect", [
        ("上行", "up"), ("上行方向", "up"), ("up", "up"), ("UP", "up"),
        ("下行", "down"), ("下行方向", "down"), ("down", "down"),
        (" 上行 ", "up"), ("上行。", "up"),
    ])
    def test_accepted_forms(self, raw, expect):
        sess = _sess(Q2, *HALF)
        sess.ask()
        out = sess.supply(raw)
        assert out["supplied_facts"] == [f'Travels(T2, Section_BC, "{expect}")']

    @pytest.mark.parametrize("raw", ["T2 是上行", "上", "U", "", "不知道", "sideways"])
    def test_rejected_forms(self, raw):
        sess = _sess(Q2, *HALF)
        sess.ask()
        with pytest.raises(SupplyRejected) as ei:
            sess.supply(raw)
        assert ei.value.reason == "no_direction_word"
        assert ei.value.slot == "direction"

    def test_rejection_is_recorded(self):
        sess = _sess(Q2, *HALF)
        sess.ask()
        with pytest.raises(SupplyRejected):
            sess.supply("T2 是上行")
        assert sess.turns[-1]["role"] == "reject"
        assert sess.turns[-1]["reason"] == "no_direction_word"


# ------------------------------------------------------------ 3. 真的参与计算

class TestItChangesTheVerdict:
    def test_capacity_2_up_is_entailed(self):
        sess = _sess(Q2, *HALF)
        sess.ask()
        out = sess.supply("上行")
        assert out["verdict"] == "ENTAILED"
        assert out["check"]["proof"]["peak_by_direction"] == {"up": 2, "down": 0}

    def test_capacity_1_up_is_conflict(self):
        sess = _sess(Q1, *HALF)
        sess.ask()
        out = sess.supply("上行")
        assert out["verdict"] == "CONFLICT"
        assert out["check"]["proof"]["train_peak_by_direction"]["up"] == 2

    def test_capacity_1_down_is_entailed(self):
        sess = _sess(Q1, *HALF)
        sess.ask()
        out = sess.supply("下行")
        assert out["verdict"] == "ENTAILED"
        assert out["check"]["proof"]["peak_by_direction"] == {"up": 1, "down": 1}

    def test_same_facts_two_answers_two_verdicts(self):
        """同一组数据、同一句话，答案不同结论相反——方向真的进了计算。"""
        a = _sess(Q1, *HALF)
        a.ask()
        b = _sess(Q1, *HALF)
        b.ask()
        assert a.supply("上行")["verdict"] == "CONFLICT"
        assert b.supply("下行")["verdict"] == "ENTAILED"


# ------------------------------------------------------------ 4. 只活在会话

class TestSessionOnly:
    def test_callers_store_is_untouched(self):
        store = _store(*HALF)
        before = len(store)
        sess = _sess(Q2, store=store)
        sess.ask()
        sess.supply("上行")
        assert len(store) == before
        assert not any("Travels(T2" in f.text for f in store.facts())

    def test_new_session_asks_again(self):
        sess = _sess(Q2, *HALF)
        sess.ask()
        sess.supply("上行")
        again = _sess(Q2, *HALF)
        assert again.ask()["action"] == "clarify"

    def test_caveat_says_it_is_session_local(self):
        sess = _sess(Q2, *HALF)
        sess.ask()
        out = sess.supply("上行")
        assert any("只活在本次会话" in c for c in out["caveats"])

    def test_supplied_facts_is_reported(self):
        sess = _sess(Q2, *HALF)
        sess.ask()
        out = sess.supply("上行")
        assert out["supplied_facts"] == ['Travels(T2, Section_BC, "up")']


# ------------------------------------------------------------ 5. 冲突 / 替换 / 重复

class TestConflictAndRepair:
    def test_opposite_existing_direction_is_not_overwritten(self):
        store = _store(*HALF)
        sess = _sess(Q2, store=store)
        sess.ask()
        # 会话期间别人往库里补了相反的方向
        store.add(Fact.from_ast(parse('fact Travels(T2, Section_BC, "down");')[0].atom))
        with pytest.raises(SupplyRejected) as ei:
            sess.supply("上行")
        assert ei.value.reason == "direction_conflict"
        assert "down" in ei.value.hint

    def test_malformed_is_replaced_not_stacked(self):
        store = _store(*HALF, 'Travels(T2, Section_BC, "sideways")')
        sess = _sess(Q2, store=store)
        first = sess.ask()
        assert first["check"]["codes"] == ["direction_malformed"]
        out = sess.supply("下行")
        assert out["verdict"] == "ENTAILED"
        assert any("替换" in c for c in out["caveats"])
        # 会话之外仍留着那条坏数据（我们改的是快照）
        assert any("sideways" in f.text for f in store.facts())

    def test_same_value_is_not_added_twice(self):
        store = _store(*HALF)
        sess = _sess(Q2, store=store)
        sess.ask()
        store.add(Fact.from_ast(parse('fact Travels(T2, Section_BC, "up");')[0].atom))
        out = sess.supply("上行")
        assert out["verdict"] == "ENTAILED"
        assert any("本来就有" in c for c in out["caveats"])


# ------------------------------------------------------------ 6. 记录

class TestTurns:
    def test_supply_turn_records_the_fact(self):
        sess = _sess(Q2, *HALF)
        sess.ask()
        out = sess.supply("上行")
        turn = out["turns"][-1]
        assert turn["role"] == "supply"
        assert turn["slot"] == "direction"
        assert turn["fact"] == 'Travels(T2, Section_BC, "up")'
        assert turn["verdict"] == "ENTAILED"
        assert len(out["turns"]) == 2

    def test_slot_carries_the_train_name(self):
        sess = _sess(Q2, *HALF)
        slot = sess.ask()["clarify"][0]
        assert slot["train"] == "T2"
        assert slot["target"] == BC


# ------------------------------------------------------------ 7. 题库

class TestBench:
    def test_two_direction_cases_converge(self):
        bench = importlib.import_module("tfm.bench.verifiable")
        rows = {r["id"]: r for r in bench.run()["rows"]}
        assert rows["dir-cap-03"]["resolved"] is True
        assert rows["dir-cap-04"]["resolved"] is True
        assert bench.run()["metrics"]["n_suppliable"] == 11   # N60 的 dir-neg-03、N61 的 dir-neg-05、N62 的 dir-flt-03 也能补
        assert bench.run()["metrics"]["resolved_after_supply_rate"] == 1.0

    def test_the_pair_really_differs(self):
        """03 补上行 → 成立；04 补上行 → 违规。只改容量，结论相反。"""
        bench = importlib.import_module("tfm.bench.verifiable")
        cases = {c["id"]: c for c in bench.CASES}
        assert cases["dir-cap-03"]["supply"]["expect_after"] == "ENTAILED"
        assert cases["dir-cap-04"]["supply"]["expect_after"] == "CONFLICT"
        assert cases["dir-cap-03"]["facts"] == cases["dir-cap-04"]["facts"]
