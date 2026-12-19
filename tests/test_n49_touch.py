"""N49（D-62）：峰值必须能被证据解释。

`_overlaps` 只报**有长度**的交叠，`_peak` 按**覆盖**采样。两条闭区间 `[0,5]` 与
`[5,10]` 在 5 这一刻确实同时被占有——峰值是 2——但交叠长度是 0。于是正文里
「峰值 2，交叠：无交叠」同时出现，读的人只能认为系统算错了。

本文件钉住：零长度接触单独列出（`touches`），`pairs` 语义不变，判定不变。
"""

from __future__ import annotations

import pytest

from tfm.check.core import (
    CheckResult, Interval, _peak, _touches, check_text,
)
from tfm.explain.render import render_check
from tfm.tsrl import parse
from tfm.knowledge.facts import Fact, FactStore


def _store(*facts: str) -> FactStore:
    s = FactStore()
    for f in facts:
        s.add(Fact.from_ast(parse(f"fact {f};")[0].atom))
    return s


def _iv(**kw):
    """`_iv(t1=(0, 5, True, True))` → dict。"""
    out = {}
    for name, spec in kw.items():
        lo, hi, lc, rc = spec
        out[name.upper()] = Interval(lo, hi, lc=lc, rc=rc, src="text")
    return out


# ------------------------------------------------------------ R1 单元：什么算接触

class TestTouches:
    def test_both_closed_meet_at_a_point(self):
        iv = _iv(t1=(0, 5, True, True), t2=(5, 10, True, False))
        assert _touches(iv) == [("T1", "T2", 5.0)]

    def test_half_open_meet_is_not_a_touch(self):
        iv = _iv(t1=(0, 5, True, False), t2=(5, 10, True, False))
        assert _touches(iv) == []

    def test_first_closed_second_open_is_not_a_touch(self):
        iv = _iv(t1=(0, 5, True, True), t2=(5, 10, False, False))
        assert _touches(iv) == []

    def test_point_window_inside_a_window(self):
        iv = _iv(t1=(0, 10, True, False), t2=(5, 5, True, True))
        assert _touches(iv) == [("T1", "T2", 5.0)]

    def test_separated_windows_have_no_touch(self):
        iv = _iv(t1=(0, 5, True, True), t2=(6, 10, True, True))
        assert _touches(iv) == []

    def test_real_overlap_is_not_a_touch(self):
        """有长度的交叠归 `pairs`，不重复记进 `touches`。"""
        iv = _iv(t1=(0, 6, True, True), t2=(5, 10, True, True))
        assert _touches(iv) == []

    def test_touch_does_not_raise_peak_above_two(self):
        iv = _iv(t1=(0, 5, True, True), t2=(5, 10, True, False))
        assert _peak(iv) == 2


# ------------------------------------------------------------ R2 文本路径

class TestTextPath:
    def test_closed_meet_yields_conflict_with_touch(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,5]，T2 占用 [5,10]，是否超容量？")
        assert r.status == "CONFLICT"
        assert r.proof["touches"] == [["T1", "T2", 5.0]]

    def test_half_open_meet_has_no_touch_key(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,5)，T2 占用 [5,10)，是否超容量？")
        assert r.status == "ENTAILED"
        assert "touches" not in r.proof

    def test_point_window_yields_touch(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,10]，T2 占用 [5,5]，是否超容量？")
        assert r.status == "CONFLICT"
        assert r.proof["touches"] == [["T1", "T2", 5.0]]

    def test_normal_overlap_does_not_gain_a_touches_key(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,5)，T2 占用 [3,8)，是否超容量？")
        assert "touches" not in r.proof
        assert r.proof["pairs"]


# ------------------------------------------------------------ R3 渲染

class TestRendering:
    def test_body_does_not_say_both_peak_two_and_no_overlap(self):
        text = render_check(check_text(
            "B—C 区段容量为 1，T1 占用 [0,5]，T2 占用 [5,10]，是否超容量？"))
        assert "无交叠" not in text
        assert "单点重合：T1、T2 在 5 这一刻" in text

    def test_body_keeps_old_wording_when_only_overlap(self):
        text = render_check(check_text(
            "B—C 区段容量为 1，T1 占用 [0,5)，T2 占用 [3,8)，是否超容量？"))
        assert "交叠：T1∩T2=[3,5)" in text
        assert "单点重合" not in text

    def test_unexplained_peak_is_admitted(self):
        """峰值 2 但既无交叠又无接触：这是内部不一致，必须自己说出来。"""
        res = CheckResult("capacity", "CONFLICT", ("space",),
                          {"peak": 2, "capacity": 1, "pairs": [], "slack": -1.0},
                          "同时占用峰值 2 超过容量 1")
        assert "内部不一致" in render_check(res)


# ------------------------------------------------------------ R5 库路径同构

class TestKbPath:
    def test_kb_windows_are_half_open_so_no_touch(self):
        from tfm.check.kb import check_capacity_kb
        st = _store("HasSectionCapacity(Section_BC, 1)",
                    "Occupancy(T1, Section_BC, 0, 5)",
                    "Occupancy(T2, Section_BC, 5, 10)")
        r = check_capacity_kb(st, section="Section_BC")
        assert r.status == "ENTAILED"
        assert "touches" not in r.proof

    def test_kb_with_closed_windows_reports_touch(self):
        from tfm.check.kb import check_capacity_kb
        st = _store("HasSectionCapacity(Section_BC, 1)")
        win = {"T1": Interval(0, 5, lc=True, rc=True, src="text"),
               "T2": Interval(5, 10, lc=True, rc=False, src="text")}
        r = check_capacity_kb(st, section="Section_BC", windows=win)
        assert r.status == "CONFLICT"
        assert r.proof["touches"] == [["T1", "T2", 5.0]]

class TestThreeWayTouch:
    """三条在同一时刻撞上：正文必须说成一句，而不是两两重复。"""

    def test_three_trains_at_one_instant_reads_once(self):
        from tfm.check.core import check_text
        from tfm.explain.render import render_check
        r = check_text("B—C 区段容量为 1，T1 占用 [0,7]，T2 占用 [3,10]，"
                       "T3 占用 [7,7]，是否超容量？")
        assert r.proof["peak"] == 3
        assert len(r.proof["touches"]) == 2  # proof 里是两两组合
        line = render_check(r).splitlines()[1]
        assert "T1、T2、T3 在 7 这一刻" in line
