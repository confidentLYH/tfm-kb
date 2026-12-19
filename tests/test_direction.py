"""N20（D-28）：占用窗的方向。

要钉住的不是"能不能加方向"，而是**加了方向以后有没有偷偷改掉旧结论**：
默认关闭时结果必须与 N18 完全一致；开启时缺方向必须拒判，不许混算双向。
"""

from __future__ import annotations

from tfm.check import check_capacity_kb, check_gap_kb
from tfm.knowledge import direction as dr
from tfm.knowledge.facts import Fact, FactStore
from tfm.knowledge.windows import segments
from tfm.tsrl import parse

BC = "Section_BC"


def _store(*facts: str) -> FactStore:
    s = FactStore()
    for f in facts:
        s.add(Fact.from_ast(parse(f"fact {f};")[0].atom))
    return s


# ------------------------------------------------------------ 读方向

def test_direction_read():
    s = _store('Travels(T1, Section_BC, "up")')
    assert dr.direction_of(s, "T1", BC) == "up"
    assert dr.directions(s, "T1") == {BC: "up"}


def test_direction_missing_is_none():
    assert dr.direction_of(_store("Occupancy(T1, Section_BC, 10, 20)"), "T1", BC) is None


def test_direction_bad_value_is_unknown_not_guessed():
    """`upward` 不是合法方向：不猜成 up，也不当 down。"""
    s = _store('Travels(T1, Section_BC, "upward")')
    assert dr.direction_of(s, "T1", BC) is None
    assert dr.directions(s, "T1") == {}


def test_classify_splits_and_reports_missing():
    s = _store('Travels(T1, Section_BC, "up")',
               'Travels(T2, Section_BC, "down")',
               "Occupancy(T1, Section_BC, 10, 20)",
               "Occupancy(T2, Section_BC, 10, 20)",
               "Occupancy(T3, Section_BC, 10, 20)")
    segs = segments(s, BC)
    by_dir, unknown = dr.classify(s, segs)
    assert [x.train for x in by_dir["up"]] == ["T1"]
    assert [x.train for x in by_dir["down"]] == ["T2"]
    assert [x.train for x in unknown["missing"]] == ["T3"]


# ------------------------------------------------------------ 默认关闭：结论不变

def test_default_off_matches_old_behaviour():
    """同一区段一上一下同时占用，默认（不分方向）仍是峰值 2 → CONFLICT。"""
    s = _store('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "down")',
               "Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 15, 20)")
    r = check_capacity_kb(s, section=BC, capacity=1)
    assert r.status == "CONFLICT" and r.proof["peak"] == 2
    assert r.proof["direction_aware"] is False


# ------------------------------------------------------------ 开启：按方向算

def test_aware_capacity_per_direction():
    """一上一下各占一条轨道，容量 1 够用——这是旧实现的假违规。"""
    s = _store('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "down")',
               "Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 10, 20)")
    r = check_capacity_kb(s, section=BC, capacity=1, direction_aware=True)
    assert r.status == "ENTAILED"
    assert r.proof["peak_by_direction"] == {"up": 1, "down": 1}
    assert r.proof["peak"] == 1


def test_aware_capacity_same_direction_still_conflicts():
    s = _store('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
               "Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 15, 20)")
    r = check_capacity_kb(s, section=BC, capacity=1, direction_aware=True)
    assert r.status == "CONFLICT" and r.proof["peak_by_direction"]["up"] == 2


def test_aware_refuses_when_direction_missing():
    s = _store('Travels(T1, Section_BC, "up")',
               "Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 10, 20)")
    r = check_capacity_kb(s, section=BC, capacity=1, direction_aware=True)
    assert r.status == "NOT_APPLICABLE" and r.codes == ("direction_unknown",)
    assert r.proof["missing_direction"] == ["T2#1"]


def test_aware_refuses_on_malformed_direction():
    s = _store('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "sideways")',
               "Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 10, 20)")
    r = check_capacity_kb(s, section=BC, capacity=1, direction_aware=True)
    assert r.status == "NOT_APPLICABLE" and "direction_malformed" in r.codes


def test_aware_gap_ignores_opposite_direction():
    """反方向不算追踪：上行 [10,12)、下行 [12.5,14) 要求间隔 2，旧实现会报违规。"""
    s = _store('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "down")',
               "Occupancy(T1, Section_BC, 10, 12)", "Occupancy(T2, Section_BC, 12.5, 14)")
    old = check_gap_kb(s, section=BC, min_gap=2)
    new = check_gap_kb(s, section=BC, min_gap=2, direction_aware=True)
    assert old.status == "REFUTED"
    assert new.status == "ENTAILED" and new.proof["compared"] == 0


def test_aware_gap_still_catches_same_direction():
    s = _store('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
               "Occupancy(T1, Section_BC, 10, 12)", "Occupancy(T2, Section_BC, 12.5, 14)")
    r = check_gap_kb(s, section=BC, min_gap=2, direction_aware=True)
    assert r.status == "REFUTED" and r.proof["violations"] == [["T1#1", "T2#1", 0.5, 2.0]]
    assert r.proof["pairing"].startswith("per-direction")


def test_aware_gap_refuses_when_direction_missing():
    s = _store("Occupancy(T1, Section_BC, 10, 12)", "Occupancy(T2, Section_BC, 12.5, 14)")
    r = check_gap_kb(s, section=BC, min_gap=2, direction_aware=True)
    assert r.status == "NOT_APPLICABLE" and r.codes == ("direction_unknown",)
