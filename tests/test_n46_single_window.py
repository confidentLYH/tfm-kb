# -*- coding: utf-8 -*-
"""N46（D-59）：一条窗的容量题，问得出、答得上。

本文件钉住四件事：
1. 问句里不许出现内部标识符（`Section_BC`）、也不许把区段截成一个字母；
2. 只有一条窗时要问「还有没有别的车」，不再要「至少两条」；
3. 「没有」是合法答案，答了就能判——但结论必须带 `partial_occupancy` 与那条 caveat；
4. 说「要澄清」就不许给空列表。
"""

from __future__ import annotations

import pytest

from tfm.llm import ask_json
from tfm.llm.contract import clarify_of
from tfm.llm.dialog import ClarifySession, SupplyRejected, converse


def _slots(payload: dict) -> list[dict]:
    return payload.get("clarify") or []


def _slot(payload: dict) -> dict:
    slots = _slots(payload)
    assert slots, f"澄清却列不出槽位：{payload.get('answer')}"
    return slots[0]


ONE = "B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？"
ONE_GAP = "B—C 区段最小间隔 3，T1 占用 [0,5)，是否满足？"


class TestQuestionIsAnswerable:
    """R1：问句用人话，不泄露内部名，不把区段截成一个字母。"""

    def test_capacity_slot_has_no_internal_id(self):
        p = ask_json(ONE)
        ask = _slot(p)["ask"]
        assert "Section_" not in ask
        assert "_" not in ask

    def test_capacity_slot_names_the_section_as_user_wrote(self):
        p = ask_json(ONE)
        assert "B—C" in _slot(p)["ask"]

    def test_short_name_is_not_used_alone(self):
        """旧实现问的是「C 至少两条占用窗」——区段只剩一个字。"""
        p = ask_json(ONE)
        assert not _slot(p)["ask"].lstrip().startswith("C 至少")

    def test_gap_slot_also_readable(self):
        p = ask_json(ONE_GAP)
        assert "B—C" in _slot(p)["ask"]
        assert "_" not in _slot(p)["ask"]

    def test_label_is_carried(self):
        p = ask_json(ONE)
        assert _slot(p).get("label") == "B—C 区段"


class TestSingleWindowAsksForTrains:
    """R2：一条窗时先问「还有没有别的车」。"""

    def test_capacity_single_window_asks_other_trains(self):
        assert _slot(ask_json(ONE))["slot"] == "other_trains"

    def test_gap_single_window_asks_other_trains(self):
        assert _slot(ask_json(ONE_GAP))["slot"] == "other_trains"

    def test_no_longer_demands_two_windows(self):
        for q in (ONE, ONE_GAP):
            assert "至少两条" not in _slot(ask_json(q))["ask"]

    def test_ask_names_the_known_train(self):
        assert "T1" in _slot(ask_json(ONE))["ask"]

    def test_zero_window_asks_for_one_not_two(self):
        p = ask_json("B—C 区段容量为 1，是否超容量？")
        s = _slot(p)
        assert s["slot"] == "window_fix"
        assert "至少两条" not in s["ask"]


class TestSoleTrainIsAnswerable:
    """R3：用户说「只有这一列车」，单窗就能判——但边界必须跟着结论。"""

    def test_capacity_sole_train_entails(self):
        p = ask_json("B—C 区段容量为 1，T1 占用 [0,5)，本区段只有这一列车，是否超容量？")
        assert p["action"] == "explain"
        assert p["verdict"] == "ENTAILED"
        assert "partial_occupancy" in p["codes"]

    def test_gap_sole_train_entails_with_zero_comparisons(self):
        p = ask_json("B—C 区段最小间隔 3，T1 占用 [0,5)，只有这一列车，是否满足？")
        assert p["verdict"] == "ENTAILED"
        proof = p["check"]["proof"]
        assert proof["compared"] == 0
        assert proof["sole_train"] is True

    def test_proof_says_the_source_is_the_user(self):
        p = ask_json("B—C 区段容量为 1，T1 占用 [0,5)，只有这一列车，是否超容量？")
        proof = p["check"]["proof"]
        assert proof["sole_train_source"] == "user"
        assert proof["occupancy_count"] == 1

    def test_caveat_states_the_boundary(self):
        p = ask_json("B—C 区段容量为 1，T1 占用 [0,5)，只有这一列车，是否超容量？")
        assert any("只按 1 条占用窗判定" in c for c in p["caveats"])

    def test_capacity_zero_with_sole_train_conflicts(self):
        p = ask_json("B—C 区段容量为 0，T1 占用 [0,5)，只有这一列车，是否超容量？")
        assert p["verdict"] == "CONFLICT"
        assert "partial_occupancy" in p["codes"]

    def test_without_the_statement_it_still_asks(self):
        """同一句话，去掉「只有这一列车」，就必须回到澄清——不替用户假设。"""
        p = ask_json(ONE)
        assert p["action"] == "clarify"


class TestSupplyYesNo:
    """R3/R4：是否回答走受理门槛，不猜模糊话。"""

    def _session(self, question=ONE):
        s = ClarifySession(question)
        s.ask()
        return s

    @pytest.mark.parametrize("answer", ["没有", "没有别的车", "无", "就这一列", "没有了"])
    def test_no_answers_are_accepted(self, answer):
        p = self._session().supply(answer)
        assert p["action"] == "explain"
        assert p["verdict"] == "ENTAILED"

    @pytest.mark.parametrize("answer", ["有", "有的", "有啊"])
    def test_yes_answers_lead_to_window(self, answer):
        with pytest.raises(SupplyRejected) as exc:
            self._session().supply(answer)
        assert exc.value.reason == "need_window"

    @pytest.mark.parametrize("answer", ["不确定", "大概吧", "说不清", ""])
    def test_vague_answers_are_rejected(self, answer):
        with pytest.raises(SupplyRejected) as exc:
            self._session().supply(answer)
        assert exc.value.reason in ("no_yes_no", "no_text")

    def test_reject_is_recorded_and_retry_works(self):
        s = self._session()
        with pytest.raises(SupplyRejected):
            s.supply("不确定")
        assert any(t.get("role") == "reject" for t in s.turns)
        p = s.supply("没有")
        assert p["verdict"] == "ENTAILED"

    def test_converse_converges(self):
        p = converse(ONE, {"other_trains": "没有"})
        assert p["action"] == "explain"
        assert p["verdict"] == "ENTAILED"


class TestNoEmptyClarify:
    """R6：说了要澄清，就必须给出一格。"""

    def test_occupy_question_has_a_slot(self):
        p = ask_json("T1 在 B—C 区段占用多少？")
        assert p["action"] == "clarify"
        s = _slot(p)
        assert s["slot"] == "window_fix"
        assert "T1" in s["ask"]

    def test_clarify_field_is_not_empty(self):
        p = ask_json("T1 在 B—C 区段占用多少？")
        assert clarify_of(_Fake(p)) is not None
        assert p["clarify"], "clarify 不许是空列表"

    def test_slots_do_not_leak_into_check_field(self):
        """`Answer.slots` 是新字段，不能顺手把 `check` 填上（D-43 的边界）。"""
        p = ask_json("T1 在 B—C 区段占用多少？")
        assert p["check"] is None


class _Fake:
    """把 payload 伪装成 Answer，供 `clarify_of` 取槽位。"""

    def __init__(self, payload: dict):
        self.action = payload["action"]
        self.slots = tuple(payload.get("clarify") or ())
        self.detail = payload.get("check") or {}


class TestBenchCasesStillAnswerable:
    """题库里那 4 道 `occupancy` 槽位题：问法变了，判定没变。"""

    @pytest.mark.parametrize("case_id", ["cap-22", "gap-13", "abs-03", "bnd-07"])
    def test_slot_has_no_internal_id(self, case_id):
        from tfm.bench.verifiable import CASES, _answer_of

        case = next(c for c in CASES if c["id"] == case_id)
        p = _answer_of(case)
        assert p["action"] == "clarify"
        for s in _slots(p):
            assert "Section_" not in s["ask"]
            assert s.get("slot") != "occupancy", "不该再要「至少两条」"
