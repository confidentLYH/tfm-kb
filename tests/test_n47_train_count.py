# -*- coding: utf-8 -*-
"""N47（D-60）：题面说了几列车，系统要听见；证据是不对称的。

本文件钉住六件事：
1. 「共 3 列车」「共三列车」「3 趟车」能被读成 3，别的说法一律不猜；
2. 证伪可以只用部分窗（已见即足够），码带 `partial_witness`；
3. 证成必须窗数不少于列车数，否则不判、要窗；
4. 零窗 + 已知列车数，要一条窗，不说「还有别的车吗」；
5. 多轮里「共 3 列车」「T2 占用 [5,10)」都要受理；
6. 题面不报列车数时，行为与 N46 完全一致（回归）。
"""

from __future__ import annotations

import pytest

from tfm.check.core import _train_count
from tfm.check.kb import (
    check_capacity_kb, check_gap_kb, _precheck, _short_windows)
from tfm.explain import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm import ask_json
from tfm.llm.contract import clarify_of
from tfm.llm.dialog import ClarifySession, SupplyRejected
from tfm.tsrl import parse


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def _slots(payload: dict) -> list[dict]:
    return payload.get("clarify") or []


THREE_ONE = "B—C 区段容量为 1，T1 占用 [0,5)，本区段共 3 列车，是否超容量？"
THREE_TWO_GAP = ("B—C 区段最小间隔 3，本区段共 3 列车，"
                 "T1 占用 [0,5)，T2 占用 [10,12)，是否满足？")
THREE_TWO_OVER = ("B—C 区段容量为 1，本区段共 3 列车，"
                  "T1 占用 [0,5)，T2 占用 [3,8)，是否超容量？")
THREE_NONE = "B—C 区段容量为 1，本区段共 3 列车，是否超容量？"


# ================================================================ R1 抽数
class TestTrainCount:
    def test_arabic(self):
        assert _train_count("本区段共 3 列车") == 3

    def test_chinese(self):
        assert _train_count("共三列车") == 3
        assert _train_count("共两趟车") == 2

    def test_without_gong(self):
        assert _train_count("这段有 4 列车") == 4

    def test_not_a_count(self):
        # 「只有这一列车」不是数量；「3 列车」在别的语境也不会被当总数
        assert _train_count("只有这一列车") is None
        assert _train_count("B—C 区段容量为 1") is None

    def test_out_of_range_chinese_is_not_guessed(self):
        assert _train_count("共十一列车") is None

    def test_eleven_arabic(self):
        # 11 是数字，能读出来；上限不在这里拦（见限制）
        assert _train_count("共 11 列车") == 11


# ================================================================ R3 证成必须全量
class TestCannotEntailOnPartial:
    def test_gap_with_two_of_three_is_not_entailed(self):
        a = answer(THREE_TWO_GAP)
        assert a.verdict == "NOT_APPLICABLE"
        assert a.action == "clarify"

    def test_gap_clarify_asks_for_the_missing_one(self):
        p = ask_json(THREE_TWO_GAP)
        slot = _slots(p)[0]
        assert slot["slot"] == "window_fix"
        assert "还缺 1 条" in slot["ask"]

    def test_capacity_with_one_of_three_does_not_ask_yes_no(self):
        p = ask_json(THREE_ONE)
        slot = _slots(p)[0]
        assert slot["slot"] == "window_fix"
        assert "还缺 2 条" in slot["ask"]
        assert "别的列车占用吗" not in slot["ask"]

    def test_zero_windows_but_known_count(self):
        p = ask_json(THREE_NONE)
        assert p["action"] == "clarify"
        slot = _slots(p)[0]
        assert slot["slot"] == "window_fix"
        assert "已知共 3 列车" in slot["ask"]

    def test_known_count_in_proof(self):
        a = answer(THREE_TWO_GAP)
        proof = (a.detail or {})["proof"]
        assert proof["known_trains"] == 3
        assert proof["occupancy_count"] == 2

    def test_all_windows_present_still_entailed(self):
        a = answer("B—C 区段容量为 1，本区段共 3 列车，"
                   "T1 占用 [0,5)，T2 占用 [5,10)，T3 占用 [10,15)，是否超容量？")
        assert a.verdict == "ENTAILED"
        assert "partial_witness" not in a.codes


# ================================================================ R2 证伪可以部分
class TestCannotRefuteOnPartialIsFine:
    def test_capacity_conflict_with_two_of_three(self):
        a = answer(THREE_TWO_OVER)
        assert a.verdict == "CONFLICT"
        assert "partial_witness" in a.codes
        proof = (a.detail or {})["proof"]
        assert proof["known_trains"] == 3
        assert proof["windows_seen"] == 2

    def test_gap_refuted_with_two_of_three(self):
        a = answer("B—C 区段最小间隔 3，本区段共 3 列车，"
                   "T1 占用 [0,5)，T2 占用 [4,6)，是否满足？")
        assert a.verdict == "REFUTED"
        assert "partial_witness" in a.codes

    def test_no_partial_witness_when_all_present(self):
        a = answer("B—C 区段容量为 1，本区段共 2 列车，"
                   "T1 占用 [0,5)，T2 占用 [3,8)，是否超容量？")
        assert a.verdict == "CONFLICT"
        assert "partial_witness" not in a.codes

    def test_caveat_explains_witness(self):
        p = ask_json(THREE_TWO_OVER)
        assert any("只用到了已见的那几条" in c for c in p["caveats"])


# ================================================================ R4 缺窗 caveat
class TestCaveat:
    def test_missing_windows_caveat_names_numbers(self):
        p = ask_json(THREE_TWO_GAP)
        assert any("共 3 列车" in c and "只见 2 条" in c for c in p["caveats"])

    def test_no_caveat_when_count_matches(self):
        p = ask_json("B—C 区段容量为 1，本区段共 2 列车，"
                     "T1 占用 [0,5)，T2 占用 [5,10)，是否超容量？")
        assert not any("缺的那几条" in c for c in p["caveats"])


# ================================================================ R5 受理
class TestSupply:
    def test_count_is_accepted(self):
        s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
        s.ask()
        p = s.supply("共 3 列车")
        assert p["action"] == "clarify"
        assert "还缺 2 条" in _slots(p)[0]["ask"]

    def test_bare_number_is_accepted(self):
        s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
        s.ask()
        assert s.supply("3")["action"] == "clarify"

    def test_window_is_accepted(self):
        s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
        s.ask()
        p = s.supply("T2 占用 [5,10)")
        assert p["verdict"] == "ENTAILED"

    def test_window_without_train_name_is_rejected(self):
        # 不给车次就不收：`other_trains` 的 target 是区段名，拿它当车名会拼出
        # 「B—C 区段 占用 [5,10)」，那不是一条能解析的窗。也不替用户编号。
        s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
        s.ask()
        with pytest.raises(SupplyRejected) as exc:
            s.supply("占用 [5,10)")
        assert exc.value.reason == "no_text"

    def test_no_still_works(self):
        s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
        s.ask()
        assert "partial_occupancy" in s.supply("没有")["codes"]

    def test_vague_is_still_rejected(self):
        s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
        s.ask()
        with pytest.raises(SupplyRejected) as exc:
            s.supply("大概吧")
        assert exc.value.reason == "no_yes_no"

    def test_supplied_window_is_traceable_in_turns(self):
        s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
        s.ask()
        p = s.supply("T2 占用 [5,10)")
        assert any(t.get("injected") == "T2 占用 [5,10)" for t in p["turns"])


# ================================================================ 回归：不报数
class TestNoRegression:
    def test_single_window_still_asks_yes_no(self):
        p = ask_json("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
        assert _slots(p)[0]["slot"] == "other_trains"

    def test_sole_train_statement_still_works(self):
        p = ask_json("B—C 区段容量为 1，T1 占用 [0,5)，只有这一列车，是否超容量？")
        assert p["verdict"] == "ENTAILED"
        assert "partial_occupancy" in p["codes"]

    def test_plain_two_windows_no_new_codes(self):
        p = ask_json("B—C 区段容量为 1，T1 占用 [0,5)，T2 占用 [3,8)，是否超容量？")
        assert p["codes"] == ["space"]


# ================================================================ 库路径
class TestKbPath:
    KB2 = ("Occupancy(T1, Section_BC, 10, 20)",
           "Occupancy(T2, Section_BC, 12, 16)")

    def test_partial_cannot_entail(self):
        st = _store(*self.KB2, "HasSectionCapacity(Section_BC, 2)")
        a = answer("BC 区段容量为 2，本区段共 3 列车，是否超容量？", store=st)
        assert a.action == "clarify"
        assert clarify_of(a)[0]["slot"] == "occupancy"

    def test_partial_can_refute(self):
        st = _store(*self.KB2, "HasSectionCapacity(Section_BC, 1)")
        a = answer("BC 区段容量为 1，本区段共 3 列车，是否超容量？", store=st)
        assert a.verdict == "CONFLICT"
        assert "partial_witness" in a.codes

    def test_single_kb_window_with_known_count(self):
        st = _store("Occupancy(T1, Section_BC, 10, 20)",
                    "HasSectionCapacity(Section_BC, 2)")
        a = answer("BC 区段容量为 2，本区段共 3 列车，是否超容量？", store=st)
        assert a.action == "clarify"
        slots = clarify_of(a)
        assert slots[0]["slot"] == "occupancy"
        assert "还缺 2 条" in slots[0]["ask"]

    def test_without_known_count_behaviour_unchanged(self):
        st = _store(*self.KB2, "HasSectionCapacity(Section_BC, 2)")
        a = answer("BC 区段容量为 2，是否超容量？", store=st)
        assert a.verdict == "ENTAILED"
        assert "partial_witness" not in a.codes

    def test_short_windows_helper(self):
        res = _short_windows("Section_BC", 3, 2, "capacity")
        assert res.status == "NOT_APPLICABLE"
        assert res.proof["known_trains"] == 3
        assert "还缺 1 条" in res.missing[0]["ask"]
