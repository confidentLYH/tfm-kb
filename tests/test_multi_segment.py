"""N17：同车多段占用——按段算，不按车压成一条（决策 D-25）。

**这个文件抓的是一个会给出错误结论的缺陷**，不是"不知道"那种保守失败：

`occupancy_map` 是 `{列车: (起, 止)}`，同一列车在同一区段有两段占用时，后一段会**覆盖**
前一段。于是 `T1 [10,20)` + `T1 [15,25)`、容量 1 的场景，峰值被算成 **1** 并判 `ENTAILED`
——明明有 2 段同时占着。这类错误比"答不知道"危险得多，因为它是确定的、看起来很有底气的错答案。

同时钉住 N17 的第二条语义约定（D-25）：**同车分段之间不算间隔违规**。一列车
`[10,20)` 与 `[20,30)` 是连续作业，把它判成"间隔不足"是假报警。
"""

from __future__ import annotations

from tfm.check import check_capacity_kb, check_gap_kb
from tfm.knowledge.facts import Fact, FactStore
from tfm.knowledge.project import project_occupancy
from tfm.knowledge.windows import read_windows, segments, windows_by_train
from tfm.tsrl import parse

BC = "Section_BC"


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ---------------------------------------------------------------- 读取层
def test_multi_segment_windows_are_preserved():
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 15, 25)")
    by_train = windows_by_train(s, BC)
    assert len(by_train["T1"]) == 2
    assert [w.start for w in by_train["T1"]] == [10.0, 15.0]


def test_segments_get_unique_labels():
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 15, 25)",
               "Occupancy(T2, Section_BC, 30, 40)")
    segs = segments(s, BC)
    assert [x.label for x in segs] == ["T1#1", "T1#2", "T2#1"]
    assert [x.train for x in segs] == ["T1", "T1", "T2"]


def test_open_and_malformed_are_not_segments():
    s = _store('Occupancy(T1, Section_BC, 10, "open")',
               'Occupancy(T2, Section_BC, "x", 30)')
    assert segments(s, BC) == []
    assert len(read_windows(s, BC)) == 2  # 窗还在，只是不可算


# ---------------------------------------------------------------- 容量
def test_same_train_two_segments_overlap_is_data_error():
    """N48 立的是"按段计数"，N50（D-63）把结论改对：同车两段重叠不是超容量，是数据矛盾。

    `peak` 仍按段数（2），但判定改用按列车的 `peak_trains`（1）——一列车不能同时占两处。
    """
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 15, 25)")
    r = check_capacity_kb(s, section=BC, capacity=1)
    assert r.status == "NOT_APPLICABLE"
    assert "same_train_overlap" in r.codes
    assert r.proof["peak"] == 2          # 按段
    assert r.proof["peak_trains"] == 1   # 按列车
    assert r.proof["pairs"] == [["T1#1", "T1#2", 15.0, 20.0]]
    assert r.proof["same_train_overlap"] == [["T1#1", "T1#2", 15.0, 20.0]]


def test_same_train_disjoint_segments_do_not_conflict():
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 20, 30)")
    r = check_capacity_kb(s, section=BC, capacity=1)
    assert r.status == "ENTAILED" and r.proof["peak"] == 1


def test_cross_train_overlap_still_detected():
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 15, 25)")
    r = check_capacity_kb(s, section=BC, capacity=1)
    assert r.status == "CONFLICT" and r.proof["peak"] == 2


def test_single_segment_keeps_old_behaviour():
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 18, 23)")
    assert check_capacity_kb(s, section=BC, capacity=1).status == "CONFLICT"
    assert check_capacity_kb(s, section=BC, capacity=2).status == "ENTAILED"


# ---------------------------------------------------------------- 间隔
def test_same_train_adjacent_segments_are_not_gap_violations():
    """D-25：连续作业不算"挨太近"，否则每辆多段作业的车都会被假报。"""
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 20, 30)")
    r = check_gap_kb(s, section=BC, min_gap=2.0)
    assert r.status == "ENTAILED"
    assert r.proof["compared"] == 0 and r.proof["violations"] == []


def test_cross_train_gap_violation_still_detected():
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 20.5, 30)")
    r = check_gap_kb(s, section=BC, min_gap=2.0)
    assert r.status == "REFUTED"
    assert r.proof["violations"] == [["T1#1", "T2#1", 0.5, 2.0]]


def test_multi_segment_mixed_trains():
    """T1 两段、T2 一段：N18 起比较**全部跨车对**，T1#1/T1#2 各与 T2#1 比一次。"""
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 20, 25)",
               "Occupancy(T2, Section_BC, 26, 30)")
    r = check_gap_kb(s, section=BC, min_gap=2.0)
    assert r.proof["compared"] == 2
    # 违规只有 T1#2（止 25）与 T2#1（起 26）这一对，间隔 1 < 2
    assert r.status == "REFUTED" and r.proof["violations"] == [["T1#2", "T2#1", 1.0, 2.0]]


# ---------------------------------------------------------------- 与投影层一致
def test_projection_sees_each_segment():
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 20, 30)")
    rows = project_occupancy(s, 15.0).rows
    assert [r["state"] for r in rows] == ["projected", "outside"]
    rows = project_occupancy(s, 25.0).rows
    assert [r["state"] for r in rows] == ["outside", "projected"]
