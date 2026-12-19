"""N48（D-61）：题面里同一列车的多条窗是**多段**，不是「后者覆盖前者」。

旧实现的错法很具体：`_windows` 用 `dict[车名]` 收窗，同车再写一条就把前一条冲掉。
`T1 占用 [0,5)，T2 占用 [3,8)，T1 占用 [10,15)` 只剩两条窗，容量峰值算成 1，
`CONFLICT` 变成 `ENTAILED`——**同一道题写不写 T1 第二段，结论相反**。
本文件钉住新语义：按段算、按段比较、按段显示；「改」只发生在多轮补充层。
"""

from __future__ import annotations

import pytest

from tfm.check.core import _base, _seg_label, _windows, check_text
from tfm.explain import answer
from tfm.llm.contract import ask_json
from tfm.llm.dialog import ClarifySession, converse


def _windows_label(text):
    return [n for n, _i, _r in _windows(text)]

# 容量 1；T1 两段与 T2 在 [3,5) 上三方交叠 → 峰值 2
STACK = ("B—C 区段容量为 1，T1 占用 [0,5)，T2 占用 [3,8)，"
         "T1 占用 [10,15)，是否超容量？")
# 同车两段紧邻（间隔 1 < 3），但同车不计间隔；T2 紧贴 T1 第二段 → 违规
GAP_SAME = "B—C 区段最小间隔 3，T1 占用 [0,5)，T1 占用 [6,7)，是否满足？"
GAP_CROSS = "B—C 区段最小间隔 3，T1 占用 [0,5)，T1 占用 [6,7)，T2 占用 [7,8)，是否满足？"


# ---------------------------------------------------------------- R1 按段解析

class TestWindowsKeepSegments:
    def test_two_segments_of_one_train_both_kept(self):
        w = _windows("T1 占用 [0,5)，T2 占用 [3,8)，T1 占用 [10,15)")
        assert [n for n, _i, _r in w] == ["T1#1", "T2", "T1#2"]

    def test_single_segment_has_no_suffix(self):
        w = _windows("T1 占用 [0,5)")
        assert [n for n, _i, _r in w] == ["T1"]

    def test_three_segments_numbered(self):
        w = _windows("T1 占用 [0,1)，T1 占用 [2,3)，T1 占用 [4,5)")
        assert [n for n, _i, _r in w] == ["T1#1", "T1#2", "T1#3"]

    def test_segment_bounds_are_the_written_ones(self):
        w = dict((n, (i.lo, i.hi)) for n, i, _r in
                 _windows("T1 占用 [0,5)，T1 占用 [10,15)"))
        assert w == {"T1#1": (0.0, 5.0), "T1#2": (10.0, 15.0)}

    @pytest.mark.parametrize("name,base", [
        ("T1", "T1"), ("T1#1", "T1"), ("T2#13", "T2"),
    ])
    def test_base_strips_suffix(self, name, base):
        assert _base(name) == base

    @pytest.mark.parametrize("name,label", [
        ("T1", "T1"), ("T1#1", "T1 第 1 段"), ("T2#3", "T2 第 3 段"),
    ])
    def test_seg_label_is_human(self, name, label):
        assert _seg_label(name) == label


# ---------------------------------------------------------------- R2 容量按段

class TestCapacityCountsEachSegment:
    def test_second_segment_of_same_train_can_flip_the_answer(self):
        """P1 硬证据：改前只留 T1 的第二段，峰值 1 → ENTAILED。"""
        r = check_text(STACK)
        assert r.status == "CONFLICT"
        assert r.proof["peak"] == 2
        assert set(r.proof["bounds"]) == {"T1#1", "T2", "T1#2"}

    def test_overlap_pair_names_the_segment(self):
        r = check_text(STACK)
        pairs = [(a, b) for a, b, _lo, _hi in r.proof["pairs"]]
        assert ("T1#1", "T2") in pairs

    def test_same_train_two_segments_overlapping_counts_twice(self):
        """同车两段重叠时按段峰值算 2（N48 的本意：不抹平）。

        N50（D-63）改的是**结论**：这两种计数得出的结论不同，不能拿按段的峰值判超容量。
        """
        r = check_text("B—C 区段容量为 1，T1 占用 [0,10)，T1 占用 [3,8)，是否超容量？")
        assert r.proof["peak"] == 2
        assert r.proof["peak_trains"] == 1
        assert r.status == "NOT_APPLICABLE"

    def test_disjoint_segments_of_one_train_do_not_raise_peak(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,5)，T1 占用 [10,15)，是否超容量？")
        assert r.status == "ENTAILED"
        assert r.proof["peak"] == 1


# ---------------------------------------------------------------- R3 间隔不计同车

class TestGapIgnoresSameTrainPairs:
    def test_same_train_segments_are_not_compared(self):
        r = check_text(GAP_SAME)
        assert r.status == "ENTAILED"
        assert r.proof["compared"] == 0
        assert r.proof["violations"] == []

    def test_cross_train_pair_still_compared(self):
        # N51（D-64）：现在是全部跨车对（T1#1/T2 与 T1#2/T2 两对），
        # T1#1 与 T2 间隔 2 也违规——旧实现漏掉的正是这一对
        r = check_text(GAP_CROSS)
        assert r.status == "REFUTED"
        assert r.proof["compared"] == 2
        assert [v[0] for v in r.proof["violations"]] == ["T1#1", "T1#2"]

    def test_same_train_pair_is_not_a_candidate(self):
        """三条窗、其中两条同车：T1#1 与 T1#2 之间不算一对（否则会误报违规）。"""
        r = check_text("B—C 区段最小间隔 1，T1 占用 [0,12)，"
                       "T1 占用 [2,10)，T2 占用 [3,9)，是否满足？")
        # 关键是违规对**都是跨车**的：T1#1/T1#2 这一对不进 violations
        assert r.status == "REFUTED"
        assert all(a != b for a, b, _lo, _hi in
                   ((v[0], _base(v[0]), v[2], v[3]) for v in r.proof["violations"]))
        assert {tuple(v[:2]) for v in r.proof["violations"]} == {("T1#1", "T2"), ("T1#2", "T2")}


# ---------------------------------------------------------------- R4 显示层不露段号

class TestDisplayHidesSegmentIds:
    def test_multi_segment_answer_has_no_hash(self):
        for q in (STACK, GAP_CROSS):
            p = ask_json(q)
            assert "#" not in p["answer"], p["answer"]

    def test_second_segment_reads_as_chinese(self):
        p = ask_json(GAP_CROSS)
        assert "T1 第 2 段" in p["answer"]

    def test_single_segment_train_keeps_plain_name(self):
        p = ask_json("B—C 区段最小间隔 1，T1 占用 [0,5)，T2 占用 [6,9)，是否满足？")
        assert "最紧：T1→T2" in p["answer"]

    def test_proof_keeps_machine_names(self):
        """正文说人话，但 `proof` 里必须是段名——那是给程序对账用的。"""
        p = ask_json(GAP_CROSS)
        # N51（D-64）：全部跨车对，第一条是 T1#1/T2（间隔 2 也违规）
        assert p["check"]["proof"]["violations"][0][0] == "T1#1"


# ---------------------------------------------------------------- R5 「改」在补充层

class TestSupplyRewritesWindow:
    def test_supply_same_train_replaces_not_appends(self):
        s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
        s.ask()
        out = s.supply("T1 占用 [20,25)")
        w = _windows(s.question)
        assert [n for n, _i, _r in w] == ["T1"]
        assert out["turns"][-1]["replaced"]

    def test_caveat_says_it_was_a_rewrite(self):
        s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
        s.ask()
        out = s.supply("T1 占用 [20,25)")
        text = " ".join(out.get("caveats") or ())
        assert "改成" in text and "不是新增一段" in text

    def test_replacing_the_broken_window_flips_the_verdict(self):
        """`T1 占用 [0,0)` 是空窗 → 后补的 `T1 占用 [20,25)` 是**改**这条坏窗，
        不是再加一段；改对了结论就从不判翻成满足。"""
        s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,0)，T2 占用 [3,8)，是否超容量？")
        assert s.ask()["action"] == "clarify"
        out = s.supply("T1 占用 [20,25)")
        assert out["verdict"] == "ENTAILED"
        assert "#" not in " ".join(_windows_label(s.question))

    def test_new_train_is_an_addition_not_a_rewrite(self):
        s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
        s.ask()
        out = s.supply("T2 占用 [20,25)")
        assert not out["turns"][-1]["replaced"]
        assert [n for n, _i, _r in _windows(s.question)] == ["T1", "T2"]

    def test_replaced_window_leaves_no_duplicate(self):
        s = ClarifySession("B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？")
        s.ask()
        s.supply("T1 占用 [20,25)")
        s.ask()
        s.supply("T1 占用 [30,35)")
        assert [n for n, _i, _r in _windows(s.question)] == ["T1"]
        assert "30" in s.question and "0,5" not in s.question


# ---------------------------------------------------------------- R6/R7 一次多条

class TestMultipleWindowsAtOnce:
    def test_two_windows_in_one_supply(self):
        p = ask_json("B—C 区段容量为 1，T1 占用 [0,5)，T2 占用 [3,8)，是否超容量？")
        assert p["verdict"] == "CONFLICT"

    def test_ask_says_multiple_are_allowed(self):
        p = ask_json("B—C 区段容量为 1，是否超容量？")
        ask = [s for s in (p.get("clarify") or []) if s.get("slot") == "window_fix"]
        assert ask and "一次给多条" in ask[0]["ask"]

    def test_converse_accepts_a_list_for_one_slot(self):
        out = converse("B—C 区段容量为 1，是否超容量？",
                       {"window_fix": ["T1 占用 [0,5)", "T2 占用 [3,8)"]})
        assert out["verdict"] == "CONFLICT"
        assert len(out["turns"]) == 3  # ask + 两轮 supply


# ---------------------------------------------------------------- 收尾：答案仍可解释

class TestStoryStaysConsistent:
    def test_answer_names_the_overlapping_pair(self):
        text = answer(STACK).text
        assert "T1 第 1 段" in text and "T2" in text
        assert "峰值 2" in text
