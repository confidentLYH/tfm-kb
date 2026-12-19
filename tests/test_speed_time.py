"""N29：按判定时刻配速（D-37）的验收测试。

要钉住的是**一件具体的事**：列车 15 时在 BC（限 120）、25 时在 XY（限 80），
问 15 时是否超速，答案不能受 XY 那条限速影响——之前"取全库最严"会把它拖成 80。

同时要守住三条边界：

- 半开区间 `[start, end)`：20 属于 XY，不属于 BC；
- 判定时刻不在任何窗内 → 答"不在轨道上"（`time`），不是含糊的"缺限速"；
- 给了 `as_of` 就要走 `K_agent(as_of)` 视图：那时还没获知/已过期的限速一律不算。
"""

from __future__ import annotations

from tfm.check import check_speed_kb
from tfm.check.speed import sections_at, sections_of
from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse


def _f(text: str, **kw):
    return Fact.from_ast(parse(f"fact {text};")[0].atom, **kw)


def _store(*items) -> FactStore:
    s = FactStore()
    for it in items:
        if isinstance(it, tuple):
            text, kw = it
            s.add(_f(text, **kw))
        else:
            s.add(_f(it))
    return s


TWO_SEGMENTS = ("HasTrainSpeed(T1, 100)", "Occupancy(T1, Section_BC, 10, 20)",
                "Occupancy(T1, Section_XY, 20, 30)",
                "SectionSpeedLimit(Section_BC, 120)", "SectionSpeedLimit(Section_XY, 80)")


# ---------------------------------------------------------------- 定位到段

def test_sections_at_respects_half_open_windows():
    s = _store(*TWO_SEGMENTS)
    assert sections_at(s, "T1", 15) == (["Section_BC"], True)
    assert sections_at(s, "T1", 25) == (["Section_XY"], True)
    # 20 是 BC 的右开端，属于 XY
    assert sections_at(s, "T1", 20) == (["Section_XY"], True)
    assert sections_at(s, "T1", 5) == ([], True)


def test_open_end_window_covers_later_times():
    s = _store("Occupancy(T1, Section_BC, 10, None)")
    assert sections_at(s, "T1", 999) == (["Section_BC"], True)


def test_falls_back_to_point_state_when_no_windows():
    s = _store("Occupies(T1, Section_BC)")
    assert sections_at(s, "T1", 10) == (["Section_BC"], False)


def test_sections_of_reads_both_occupancy_shapes():
    """D-21 拆出的两种形态都要认，只认一种会漏段。"""
    s = _store("Occupies(T1, Section_BC)", "Occupancy(T1, Section_XY, 10, 20)")
    assert sections_of(s, "T1") == ["Section_BC", "Section_XY"]


# ---------------------------------------------------------------- 核心：不再被另一段拖累

def test_time_aware_lookup_ignores_the_other_segment():
    s = _store(*TWO_SEGMENTS)
    # 无 as_of：保守地取全库最严（80）→ 判超速
    assert check_speed_kb(s, train="T1", text_speed=100).status == "REFUTED"
    # 15 时在 BC，限 120 → 不超速。这正是 N29 要修的失真。
    ok = check_speed_kb(s, train="T1", as_of=15, text_speed=100)
    assert ok.status == "ENTAILED"
    assert ok.proof["limit_kmh"] == 120 and ok.proof["sections_source"] == "window"


def test_time_aware_lookup_uses_the_current_segment_limit():
    s = _store(*TWO_SEGMENTS)
    bad = check_speed_kb(s, train="T1", as_of=25, text_speed=100)
    assert bad.status == "REFUTED" and bad.proof["limit_kmh"] == 80


def test_time_aware_lookup_reports_when_train_is_off_track():
    s = _store(*TWO_SEGMENTS)
    r = check_speed_kb(s, train="T1", as_of=5, text_speed=100)
    assert r.status == "NOT_APPLICABLE" and r.codes == ("time",)
    assert "不在任何区段" in r.note


def test_overlapping_windows_take_the_stricter():
    s = _store("HasTrainSpeed(T1, 100)", "Occupancy(T1, Section_BC, 10, 20)",
               "Occupancy(T1, Section_XY, 10, 20)",
               "SectionSpeedLimit(Section_BC, 120)", "SectionSpeedLimit(Section_XY, 80)")
    r = check_speed_kb(s, train="T1", as_of=15, text_speed=100)
    assert r.status == "REFUTED" and r.proof["limit_kmh"] == 80
    assert "同刻多段" in r.proof["limit_note"]


# ---------------------------------------------------------------- 视图裁剪

def test_limit_known_later_is_not_used():
    """限速 30 时才获知，问 15 时 → 那时还不知道，不能拿来判。"""
    s = _store("HasTrainSpeed(T1, 100)", "Occupancy(T1, Section_BC, 10, 40)",
               ("SectionSpeedLimit(Section_BC, 80)", {"t_known": 30.0}))
    r = check_speed_kb(s, train="T1", as_of=15, text_speed=100)
    assert r.status == "NOT_APPLICABLE" and "unbound" in r.codes
    assert r.proof["closed"] is False
    # 获知之后就能用
    assert check_speed_kb(s, train="T1", as_of=35, text_speed=100).status == "REFUTED"


def test_expired_limit_is_not_used():
    s = _store("HasTrainSpeed(T1, 100)", "Occupancy(T1, Section_BC, 10, 40)",
               ("SectionSpeedLimit(Section_BC, 80)", {"t_valid": (0.0, 20.0)}))
    assert check_speed_kb(s, train="T1", as_of=15, text_speed=100).status == "REFUTED"
    later = check_speed_kb(s, train="T1", as_of=25, text_speed=100)
    assert later.status == "NOT_APPLICABLE" and "unbound" in later.codes


def test_speed_known_later_is_reported_as_missing():
    s = _store(("HasTrainSpeed(T1, 100)", {"t_known": 30.0}),
               "Occupancy(T1, Section_BC, 10, 40)", "SectionSpeedLimit(Section_BC, 120)")
    r = check_speed_kb(s, train="T1", as_of=15, text_limit=120)
    assert r.status == "NOT_APPLICABLE" and "unbound" in r.codes
    assert "缺列车速度" in r.note


def test_closure_still_works_with_time():
    s = _store("HasTrainSpeed(T1, 100)", "Occupancy(T1, Section_BC, 10, 20)",
               "LimitsClosed(Section_BC)")
    r = check_speed_kb(s, train="T1", as_of=15, text_speed=100)
    assert r.status == "NOT_APPLICABLE" and r.proof["closed"] is True


# ---------------------------------------------------------------- 端到端

def test_explain_passes_the_time_through():
    s = _store(*TWO_SEGMENTS)
    q = "T1 速度记为 100 km/h，是否超速？"
    at15 = answer(q, store=s, as_of=15)
    assert "check:source=kb" in at15.trace and at15.verdict == "ENTAILED"
    at25 = answer(q, store=s, as_of=25)
    assert at25.verdict == "REFUTED"
    # 不给时刻 → 保守取最严，仍是 REFUTED（N28 的行为不变）
    assert answer(q, store=s).verdict == "REFUTED"
