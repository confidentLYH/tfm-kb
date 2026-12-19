"""N44（D-56）：窗的形态要分得清。

四件事：
- `point`（起止相同、双闭）是一个时刻，占一列车，**要写进证据**；
- `empty`（起止相同、至少一端开）是空窗，**不能说成缺窗**；
- `inverted`（止小于起）可能是写反、也可能是跨零点，**不能只说出一种**；
- 正常题的 `proof` 一个键都不多。
"""

from __future__ import annotations

import pytest

from tfm.check.core import REGIMES, Interval, _windows, check_text, regime_of
from tfm.explain.policy import CODE_POLICY, PRECEDENCE, action_for

CAP = "T1 占用 {}，T2 占用 [0,5)，B—C 区段容量为 1，是否超容量？"


def _cap(window: str):
    return check_text(CAP.format(window))


class TestRegimeOf:
    @pytest.mark.parametrize("iv,want", [
        (Interval(0, 5, True, False), "normal"),
        (Interval(0, 0, True, True), "point"),        # 双闭：一个时刻
        (Interval(0, 0, True, False), "empty"),       # 右开：空
        (Interval(0, 0, False, True), "empty"),       # 左开：空
        (Interval(0, 0, False, False), "empty"),      # 双开：空
        (Interval(20, 10, True, False), "inverted"),  # 止小于起
    ])
    def test_regimes(self, iv, want):
        assert regime_of(iv) == want

    def test_regimes_are_a_closed_set(self):
        assert REGIMES == ("normal", "point", "empty", "inverted")

    def test_windows_returns_everything(self):
        got = _windows("T1 占用 [0,0)，T2 占用 [20,10)，T3 占用 [1,2)")
        assert {n: r for n, _iv, r in got} == {"T1": "empty", "T2": "inverted", "T3": "normal"}

    def test_only_normal_and_point_are_usable(self):
        win = _windows("T1 占用 [0,0)，T2 占用 [20,10)，T3 占用 [1,2)，T4 占用 [3,3]")
        usable = {n for n, _iv, r in win if r in ("normal", "point")}
        assert usable == {"T3", "T4"}

    def test_empty_property_agrees_with_regime(self):
        """`Interval.empty` 必须与 `regime_of` 同口径，否则又会有人拿它过滤。"""
        for iv in (Interval(0, 5, True, False), Interval(0, 0, True, True),
                   Interval(0, 0, True, False), Interval(20, 10, True, True)):
            assert iv.empty == (regime_of(iv) == "empty")


class TestPointWindow:
    def test_point_counts_as_occupied(self):
        r = _cap("[0,0]")
        assert r.status == "CONFLICT"
        assert r.proof["peak"] == 2

    def test_point_is_named_in_evidence(self):
        r = _cap("[0,0]")
        assert r.proof["point_windows"] == ["T1"]

    def test_normal_question_has_no_extra_keys(self):
        r = check_text("T1 占用 [0,5)，T2 占用 [1,2)，B—C 区段容量为 1，是否超容量？")
        assert "point_windows" not in r.proof
        assert "empty_windows" not in r.proof


class TestEmptyWindow:
    @pytest.mark.parametrize("window", ["[0,0)", "(0,0]", "(0,0)"])
    def test_empty_is_not_missing(self, window):
        r = _cap(window)
        assert r.status == "NOT_APPLICABLE"
        assert r.codes == ("empty_window",)
        assert "空窗" in r.note

    def test_slot_is_window_fix_not_occupancy(self):
        """空窗来自**题面**，重说一句就能改，所以是 `window_fix`（可补）。
        `occupancy_fix` 留给「去改库」，两者不能混——否则用户被告知要去改一个并不存在的事实库。"""
        r = _cap("[0,0)")
        assert r.missing[0]["slot"] == "window_fix"
        assert "正确写法" in r.missing[0]["ask"]

    def test_dialog_can_supply_it(self):
        from tfm.llm.dialog import SUPPLIABLE, can_supply
        assert can_supply("window_fix")
        assert "window_fix" in SUPPLIABLE

    def test_empty_with_two_good_windows_does_not_block(self):
        q = "T1 占用 [0,0)，T2 占用 [0,5)，T3 占用 [1,2)，B—C 区段容量为 1，是否超容量？"
        r = check_text(q)
        assert r.status == "CONFLICT"
        assert r.proof["empty_windows"] == ["T1"]

    def test_empty_does_not_count_towards_peak(self):
        """`[0,0)` 不占时刻：峰值只由 T2、T3 决定。"""
        q = "T1 占用 [0,0)，T2 占用 [0,5)，T3 占用 [1,2)，B—C 区段容量为 2，是否超容量？"
        r = check_text(q)
        assert r.proof["peak"] == 2
        assert r.status == "ENTAILED"

    def test_gap_also_reports_empty_window(self):
        q = "T1 占用 [0,0)，T2 占用 [5,6)，间隔至少 2，是否满足？"
        r = check_text(q)
        assert r.codes == ("empty_window",)
        assert r.kind == "gap"

    def test_policy_says_clarify(self):
        assert CODE_POLICY["empty_window"][0] == "clarify"
        assert action_for({"empty_window"}) == "clarify"
        assert "empty_window" in PRECEDENCE


class TestInvertedSaysBoth:
    @pytest.mark.parametrize("window", ["[23,1)", "[20,10)"])
    def test_two_readings_are_both_mentioned(self, window):
        r = _cap(window)
        assert r.codes == ("inverted",)
        assert "可能是写反了" in r.note
        assert "也可能是跨零点" in r.note

    def test_it_says_it_does_not_do_cross_day(self):
        r = _cap("[23,1)")
        assert "不按跨日算" in r.note

    def test_still_asks_to_fix(self):
        r = _cap("[23,1)")
        assert r.missing[0]["slot"] == "window_fix"


class TestNoVerdictChange:
    """这一轮只加证据与措辞，**判定一个都没动**（快照里 78 题 verdict/action 全同）。"""

    def test_capacity_conflict_unchanged(self):
        r = check_text("T1 占用 [0,5)，T2 占用 [1,2)，B—C 区段容量为 1，是否超容量？")
        assert (r.status, r.codes) == ("CONFLICT", ("space",))

    def test_normal_entailed_unchanged(self):
        r = check_text("T1 占用 [0,5)，T2 占用 [6,8)，B—C 区段容量为 2，是否超容量？")
        assert r.status == "ENTAILED"
