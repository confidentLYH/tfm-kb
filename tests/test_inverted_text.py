"""N40（D-52）：文本路径的窗写反 = 数据错，不是数据缺。

旧行为：`[20,10)` 被当空区间默默丢掉，剩一条窗 → 「缺占用区间」+ 请补第二条窗。
用户明明给了两条，系统让他去补一条已经存在的窗。补完还是错。

这一族的验收只有三条：

1. 写反要报 `inverted`，槽位是「改」不是「补」（`occupancy_fix`）；
2. 坏窗不进算术——即使容量看着够，也不许用少算的峰值证明「够用」；
3. 没写反的窗照常判，零长度窗不算写反。
"""

from __future__ import annotations

from tfm.check.core import _inverted, check_text
from tfm.explain.policy import action_for


class TestInvertedIsReported:
    def test_capacity_reports_inverted(self):
        got = check_text("T1 占用 [0,5)，T2 占用 [20,10)，容量为 1，是否够用？")
        assert got.status == "NOT_APPLICABLE"
        assert "inverted" in got.codes
        assert got.proof["inverted"] == [["T2", 20.0, 10.0]]

    def test_note_says_wrong_direction_not_missing(self):
        got = check_text("T1 占用 [0,5)，T2 占用 [20,10)，容量为 1，是否够用？")
        assert "止端 10 早于起端 20" in got.note
        # N44：不再只说「先确认端点」——写反与跨零点在数值上分不开，就得都说
        assert "可能是写反了" in got.note and "也可能是跨零点" in got.note
        assert "缺" not in got.note

    def test_slot_asks_to_fix_not_supply(self):
        got = check_text("T1 占用 [0,5)，T2 占用 [20,10)，容量为 1，是否够用？")
        assert got.missing and got.missing[0]["slot"] == "window_fix"
        assert "正确起止" in got.missing[0]["ask"]

    def test_gap_reports_inverted(self):
        got = check_text("T1 占用 [0,5)，T2 占用 [20,10)，间隔至少 2，是否满足？")
        assert got.status == "NOT_APPLICABLE"
        assert "inverted" in got.codes

    def test_bad_window_never_enters_arithmetic(self):
        """坏窗必须不参与算术：proof 里不该出现 peak / min_slack 这类算出来的东西。"""
        got = check_text("T1 占用 [0,5)，T2 占用 [20,10)，容量为 1，是否够用？")
        assert "peak" not in got.proof
        assert "slack" not in got.proof

    def test_one_good_window_does_not_cancel_the_bad_one(self):
        got = check_text("T1 占用 [0,5)，T2 占用 [20,10)，T3 占用 [1,3)，容量为 2，是否够用？")
        assert "inverted" in got.codes
        assert "peak" not in got.proof

    def test_off_by_one_still_inverted(self):
        got = check_text("T1 占用 [0,5)，T2 占用 [30,29)，容量为 1，是否够用？")
        assert "inverted" in got.codes

    def test_scanner_finds_all_bad_windows(self):
        assert _inverted("T1 占用 [20,10)，T2 占用 [40,30)，容量为 1") == [
            ("T1", 20.0, 10.0), ("T2", 40.0, 30.0)]


class TestGoodWindowsAreNotBlocked:
    def test_normal_windows_still_judged(self):
        got = check_text("T1 占用 [0,5)，T2 占用 [10,15)，容量为 1，是否够用？")
        assert got.status == "ENTAILED"
        assert not got.codes

    def test_zero_length_closed_is_a_moment_not_inverted(self):
        """`[0,0]` 是两端皆闭的单点区间：一个时刻，不是写反。"""
        assert _inverted("T1 占用 [0,0]，T2 占用 [1,2)，容量为 1") == []
        got = check_text("T1 占用 [0,0]，T2 占用 [1,2)，容量为 1，是否够用？")
        assert got.status == "ENTAILED"

    def test_zero_length_half_open_is_empty_not_inverted(self):
        """`[0,0)` 什么都不含——它是空窗，仍按「缺」处理，也不该被误报成写反。"""
        assert _inverted("T1 占用 [0,0)，T2 占用 [1,2)，容量为 1") == []
        got = check_text("T1 占用 [0,0)，T2 占用 [1,2)，容量为 1，是否够用？")
        assert got.status == "NOT_APPLICABLE"
        # N44：空窗单列（`empty_window`），不再混在 `unbound` 里说成「缺窗」
        assert "empty_window" in got.codes
        assert "inverted" not in got.codes
        assert "空窗" in got.note


class TestPolicy:
    def test_inverted_asks_for_a_fix_not_a_conclusion(self):
        assert action_for({"inverted"}) == "clarify"

    def test_reason_mentions_wrong_direction(self):
        from tfm.explain.policy import reasons_for

        assert any("写反" in r for r in reasons_for({"inverted"}))
