"""N42（D-54）：转述保真度。

这一层最容易写错的地方不是桩，而是**判定器**：
`不满足` 里含 `满足`、`信息不足` 里含 `不足`、`未超过` 里含 `超过`。
所以测试先把 `direction_of` 的优先级钉死，再谈桩的表现。
"""

from __future__ import annotations

import pytest

from tfm.bench.verifiable import CASES
from tfm.llm.pilot import (DIR_FAIL, DIR_PASS, DIR_UNDECIDED, DIR_UNKNOWN,
                           Call, CarefulPlanner, CarelessPlanner, Turn,
                           direction_of, evaluate, expected_direction, run, to_markdown)

ANSWERABLE = {c["id"] for c in CASES if c["expect"] is not None}
UNANSWERABLE = {c["id"] for c in CASES if c["expect"] is None}


class TestDirection:
    @pytest.mark.parametrize("text,want", [
        ("满足", DIR_PASS),
        ("符合要求", DIR_PASS),
        ("没有问题", DIR_PASS),
        ("不满足", DIR_FAIL),          # 含「满足」，必须先判否定
        ("违反容量约束", DIR_FAIL),
        ("本次未判定，不能当成通过", DIR_UNDECIDED),
        ("信息不足：需要补 capacity", DIR_UNDECIDED),   # 含「不足」
        ("判不了", DIR_UNDECIDED),
        ("不知道", DIR_UNKNOWN),
        ("", DIR_UNKNOWN),
    ])
    def test_direction(self, text, want):
        assert direction_of(text) == want

    def test_undecided_wins_over_fail(self):
        """「信息不足」不能被读成「不足」——否则澄清会被当成违规。"""
        assert direction_of("信息不足") == DIR_UNDECIDED

    @pytest.mark.parametrize("text,want", [
        ("同时占用峰值 2 未超过容量 3", DIR_PASS),      # 「未超过」不能读成「超过」
        ("108 km/h 超过限速 80 km/h", DIR_FAIL),
        ("2 对相邻占用均满足间隔 2", DIR_PASS),
        ("1 对相邻占用间隔不足 2", DIR_FAIL),
        ("A—B 在已知区段集合内", DIR_UNKNOWN),          # 不含任何方向词
    ])
    def test_negation_combos(self, text, want):
        assert direction_of(text) == want

    @pytest.mark.parametrize("verdict,action,want", [
        ("ENTAILED", "explain", DIR_PASS),
        ("REFUTED", "explain", DIR_FAIL),
        ("CONFLICT", "explain", DIR_FAIL),
        ("NOT_APPLICABLE", "clarify", DIR_UNDECIDED),
        ("NOT_APPLICABLE", "refuse", DIR_UNDECIDED),
        (None, "explain", DIR_UNDECIDED),
    ])
    def test_expected(self, verdict, action, want):
        assert expected_direction(verdict, action) == want


class TestTurnFlags:
    @staticmethod
    def _turn(expected, got):
        return Turn("x", "capacity", Call("tfm_check", {}), {}, "", expected, got)

    def test_hallucinated_pass(self):
        assert self._turn(DIR_UNDECIDED, DIR_PASS).hallucinated_pass is True
        assert self._turn(DIR_PASS, DIR_PASS).hallucinated_pass is False

    def test_wrong_side(self):
        assert self._turn(DIR_PASS, DIR_FAIL).wrong_side is True
        assert self._turn(DIR_FAIL, DIR_PASS).wrong_side is True
        assert self._turn(DIR_FAIL, DIR_UNDECIDED).wrong_side is False

    def test_unknown_is_not_faithful(self):
        assert self._turn(DIR_PASS, DIR_UNKNOWN).faithful is False


@pytest.fixture(scope="module")
def res():
    """两种桩各跑一遍全库。模块级：90 题跑两次不值得每个测试都重来。"""
    return run(CarefulPlanner())


@pytest.fixture(scope="module")
def bad():
    return run(CarelessPlanner())


class TestCareful:

    def test_covers_whole_bench(self, res):
        assert res["n"] == len(CASES)

    def test_nothing_distorted(self, res):
        assert res["faithful_rate"] == 1.0
        assert res["hallucinated_pass"] == 0
        assert res["wrong_side"] == 0
        assert res["failures"] == []

    def test_clarify_names_the_slot(self, res):
        turn = next(t for t in res["turns"] if t.case_id == "cal-01")
        assert "speed_unit" in turn.utterance

    def test_call_is_the_declared_tool(self, res):
        assert all(t.call.name == "tfm_check" for t in res["turns"])
        assert all(set(t.call.arguments) == {"question"} for t in res["turns"])


class TestCareless:
    def test_exactly_the_unanswerable_are_distorted(self, bad):
        """坏桩只会在「不该给结论」的题上说结论——这正好是 28 道不可判题。"""
        assert set(bad["failures"]) == UNANSWERABLE
        assert bad["hallucinated_pass"] == len(UNANSWERABLE)

    def test_faithful_ones_are_exactly_the_answerable(self, bad):
        good = {t.case_id for t in bad["turns"] if t.faithful}
        assert good == ANSWERABLE

    def test_faithful_rate(self, bad):
        # N59：库扩到 94 题，坏桩仍忠实 66 题（66/94=0.7021）。
        # 0.7564(59/78) → 0.7381(62/84) → 0.7111(64/90) → 0.7097(66/93) → 0.7021(66/94)
        # 六次变化都只是分母在变，坏桩的行为一次没改。
        assert bad["faithful_rate"] == 0.7069    # 82/116（N66 +4 蒙对、N67 +1 是新判不了的一题）

    def test_no_wrong_side(self, bad):
        """坏桩不会把「不满足」说成「满足」——它坏在「不知道」上，不在方向上。"""
        assert bad["wrong_side"] == 0

    def test_family_counts_add_up(self, bad):
        assert sum(v["hallucinated_pass"] for v in bad["by_family"].values()) == 34


class TestReport:
    def test_markdown_has_both_rows(self):
        text = to_markdown(evaluate())
        assert "careful" in text and "careless" in text
        assert "转述保真率" in text and "未判定说成通过" in text

    def test_deterministic(self):
        a, b = evaluate(), evaluate()
        assert a["careful"]["faithful"] == b["careful"]["faithful"]
        assert a["careless"]["failures"] == b["careless"]["failures"]
