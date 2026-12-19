"""N39：区间端点开闭（D-49）验收测试。

要钉住的事只有一条：**括号写法不同，不等于没给数据**。

旧版正则只认 `[a,b)`，于是 `(10,20]` / `[10,20]` 一条都匹配不上；
两条窗只剩一条，检查层报「缺占用区间」，还弹出一个「请补第二条窗」的澄清——
用户明明给了两条，系统却说没给。这不是判错，是**把人引向一个不需要的补救动作**。

另一半是端点共享：`[0,5]` 与 `[5,10)` 在 5 这一刻两条都占，峰值 2；
写成 `[0,5)` 与 `[5,10)` 就只有 1 条。旧版把开闭当噪音吞掉，
等于替用户决定「端点不算占用」。
"""

from __future__ import annotations

import pytest

from tfm.check.core import Interval, check_text


def _cap(text: str):
    return check_text(text)


class TestFourBrackets:
    @pytest.mark.parametrize("left,right", [("[", ")"), ("(", "]"), ("[", "]"), ("(", ")")])
    def test_all_four_combinations_are_read(self, left, right):
        """四种组合都必须认出来：不再是「缺占用区间」。"""
        q = (f"T1 占用 {left}10,20{right}，T2 占用 [12,16)，容量为 1，是否够用？")
        r = _cap(q)
        assert r.kind == "capacity"
        assert r.status != "NOT_APPLICABLE", f"{left}10,20{right} 没被认出来：{r.note}"
        assert r.proof["bounds"]["T1"] == f"{left}10,20{right}"

    def test_reversed_style_previously_looked_like_missing_data(self):
        """N39 的病根：`(10,20]` 曾经让两条窗变成一条，报「缺占用区间」。"""
        r = _cap("T1 占用 (10,20]，T2 占用 [12,16)，容量为 1，是否够用？")
        assert r.status == "CONFLICT"
        assert r.proof["peak"] == 2
        assert set(r.proof["bounds"]) == {"T1", "T2"}


class TestSharedEndpoint:
    def test_both_closed_means_two_trains_at_the_point(self):
        """`[0,5]` 与 `[5,10)` 在 5 这一刻都在 → 峰值 2 → 容量 1 不够。"""
        r = _cap("T1 占用 [0,5]，T2 占用 [5,10)，容量为 1，是否够用？")
        assert r.status == "CONFLICT"
        assert r.proof["peak"] == 2

    def test_half_open_touching_is_still_one(self):
        """半开首尾相接仍然只算 1 列——老约定不能被这次改动带走。"""
        r = _cap("T1 占用 [0,5)，T2 占用 [5,10)，容量为 1，是否够用？")
        assert r.status == "ENTAILED"
        assert r.proof["peak"] == 1

    def test_both_open_means_nobody_at_the_point(self):
        """`(10,20)` 与 `(20,30)`：20 这一刻两条都不含 → 峰值 1。"""
        r = _cap("T1 占用 (10,20)，T2 占用 (20,30)，容量为 1，是否够用？")
        assert r.status == "ENTAILED"
        assert r.proof["peak"] == 1

    def test_one_closed_one_open_at_shared_point(self):
        """`(10,20]` 与 `(20,30)`：20 只被前一条含住 → 峰值 1。"""
        r = _cap("T1 占用 (10,20]，T2 占用 (20,30)，容量为 1，是否够用？")
        assert r.status == "ENTAILED"
        assert r.proof["peak"] == 1

    def test_identical_closed_intervals_peak_is_two(self):
        r = _cap("T1 占用 [10,20]，T2 占用 [10,20]，容量为 2，是否够用？")
        assert r.status == "ENTAILED" and r.proof["peak"] == 2
        r1 = _cap("T1 占用 [10,20]，T2 占用 [10,20]，容量为 1，是否够用？")
        assert r1.status == "CONFLICT"


class TestEvidence:
    def test_bounds_are_in_proof(self):
        r = _cap("T1 占用 [10,20)，T2 占用 [12,16)，容量为 1，是否够用？")
        assert r.proof["bounds"] == {"T1": "[10,20)", "T2": "[12,16)"}

    def test_non_half_open_is_called_out_in_the_note(self):
        """不是标准写法就得说出来，不能让读者以为按 `[a,b)` 算的。"""
        r = _cap("T1 占用 (10,20]，T2 占用 [12,16)，容量为 1，是否够用？")
        assert "端点开闭按题面括号计" in r.note
        assert "T1 (10,20]" in r.note

    def test_half_open_keeps_the_old_wording(self):
        r = _cap("T1 占用 [10,20)，T2 占用 [22,30)，容量为 1，是否够用？")
        assert "首尾相接不计交叠" in r.note

    def test_gap_proof_also_carries_bounds(self):
        r = _cap("T1 占用 [10,20]，T2 占用 [20,30]，间隔至少 2，是否满足？")
        assert r.kind == "gap"
        assert r.proof["bounds"]["T1"] == "[10,20]"


class TestIntervalArithmetic:
    def test_point_interval_is_alive(self):
        """`[10,10]` 是一个时刻上的一条占用，不是空区间。"""
        iv = Interval(10.0, 10.0, lc=True, rc=True)
        assert not iv.empty and iv.covers(10.0)

    def test_open_point_interval_is_empty(self):
        """`(10,10)` 里没有任何时刻，不能当成「占了一瞬间」。"""
        assert Interval(10.0, 10.0, lc=False, rc=True).empty
        assert Interval(10.0, 10.0, lc=True, rc=False).empty

    def test_reversed_interval_is_empty(self):
        # N44：反序不是「空」，是「反序」——两者混用正是 N40 修掉的那个 bug 的温床
        assert not Interval(20.0, 10.0, lc=True, rc=True).empty

    def test_empty_interval_is_dropped(self):
        """`(10,10)` 不参与算术，也不判 1 列。N44 起报 `empty_window` 而不是 `unbound`：
        窗写了但是空的，让人「再补一条」解决不了——补完那条空窗还在。"""
        r = _cap("T1 占用 [0,5)，T2 占用 (10,10)，容量为 1，是否够用？")
        assert r.status == "NOT_APPLICABLE"
        assert r.codes == ("empty_window",)
        assert r.proof["empty_windows"] == ["T2"]

    def test_gap_reads_at_least_after_the_word(self):
        """「间隔至少 2」与「至少间隔 2」是同义句。"""
        r = _cap("T1 占用 [10,20)，T2 占用 [25,30)，间隔至少 2，是否满足？")
        assert r.kind == "gap" and r.proof["min_gap"] == 2.0
