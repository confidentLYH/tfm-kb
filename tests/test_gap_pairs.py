"""N18：间隔检查改全跨车对——消掉"排序相邻"的漏判（决策 D-26）。

N17 的间隔检查只比较**按起点排序后的相邻段**。这在嵌套布局下会漏判：

    A [10,30)   B [12,14)   C [16,18)

排序后是 A、B、C，于是只比较 (A,B)、(B,C)。**A 与 C 从不"相邻"**，而 A 又整段占着
`[10,30)`、C 在 `[16,18)` 进来——两车实际相隔 −14（交叠），却被判成"没比较"，
结论 `ENTAILED`（都满足间隔）。这是错答案，不是保守失败。

本文件钉住：比较集合是全跨车段对；同车仍不比（D-25）；交叠时 `actual` 为负并被判违规。
"""

from __future__ import annotations

from tfm.check import check_gap_kb
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

BC = "Section_BC"


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


NESTED = ("Occupancy(T1, Section_BC, 10, 30)",
          "Occupancy(T2, Section_BC, 12, 14)",
          "Occupancy(T3, Section_BC, 16, 18)")


def test_nested_segments_are_compared():
    """旧实现只比 (T1,T2)、(T2,T3)，会漏掉 T1-T3 这对。"""
    r = check_gap_kb(_store(*NESTED), section=BC, min_gap=2.0)
    assert r.proof["compared"] == 3            # C(3,2)=3 对跨车
    assert r.proof["pairing"] == "all-cross-train"
    assert r.status == "REFUTED"
    pairs = {tuple(v[:2]) for v in r.proof["violations"]}
    assert ("T1#1", "T3#1") in pairs


def test_overlap_shows_negative_gap():
    r = check_gap_kb(_store(*NESTED), section=BC, min_gap=2.0)
    v = [x for x in r.proof["violations"] if x[0] == "T1#1" and x[1] == "T3#1"][0]
    assert v[2] == 16.0 - 30.0 == -14.0


def test_disjoint_cross_train_pairs_pass():
    s = _store("Occupancy(T1, Section_BC, 10, 20)",
               "Occupancy(T2, Section_BC, 22, 25)",
               "Occupancy(T3, Section_BC, 27, 30)")
    r = check_gap_kb(s, section=BC, min_gap=2.0)
    assert r.status == "ENTAILED" and r.proof["compared"] == 3
    assert r.proof["violations"] == []


def test_same_train_pairs_are_still_skipped():
    """D-25 未变：同车分段之间不算一对（只比跨车对）。

    N51（D-64）改的是结论：同车两段重叠 → 数据矛盾，不再判「满足」。
    """
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 12, 18)",
               "Occupancy(T2, Section_BC, 30, 35)")
    r = check_gap_kb(s, section=BC, min_gap=2.0)
    assert r.proof["compared"] == 2          # 只有 T1#1/T2#1 与 T1#2/T2#1
    assert r.status == "NOT_APPLICABLE"
    assert "same_train_overlap" in r.codes


def test_distance_is_order_independent():
    """先给晚的段、后给早的段，得到同一个 actual（不能只算 b.start-a.end）。"""
    early = _store("Occupancy(T2, Section_BC, 26, 30)", "Occupancy(T1, Section_BC, 20, 25)")
    late = _store("Occupancy(T1, Section_BC, 20, 25)", "Occupancy(T2, Section_BC, 26, 30)")
    a = check_gap_kb(early, section=BC, min_gap=2.0)
    b = check_gap_kb(late, section=BC, min_gap=2.0)
    assert a.status == b.status == "REFUTED"
    assert sorted(v[2] for v in a.proof["violations"]) == sorted(v[2] for v in b.proof["violations"])


def test_two_train_adjacent_still_flagged():
    """常规回归：两车紧邻（间隔 0 < 2）必须仍然违规。"""
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 20, 23)")
    r = check_gap_kb(s, section=BC, min_gap=2.0)
    assert r.status == "REFUTED" and r.proof["violations"] == [["T1#1", "T2#1", 0.0, 2.0]]
