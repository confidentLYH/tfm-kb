"""N13：结构约束检查的 KB 入口（`check_capacity_kb` / `check_gap_kb`）。

为什么单独测：`check_text` 从题面正则里抠区间，`check_*_kb` 从事实库读 `Occupancy/4`。
两条路必须给同一个结论——否则就是又一个"两条路各说各话"的 D-20。
最后一组测试专门做这个对照：把 B2 三条容量/间隔样本的知识块入库，比对两条路径的判定。
"""

from __future__ import annotations

import pytest

from tfm.check import (check_capacity_kb, check_gap_kb, check_text,
                       occupancy_windows)
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse


def _store(*facts: str) -> FactStore:
    s = FactStore()
    for f in facts:
        s.add(Fact.from_ast(parse(f"fact {f};")[0].atom))
    return s


BC = "Section_BC"
OVERLAP = ("Occupancy(T1, Section_BC, 10, 20)",
           "Occupancy(T2, Section_BC, 18, 23)")
TOUCHING = ("Occupancy(T1, Section_BC, 10, 20)",
            "Occupancy(T2, Section_BC, 20, 23)")


# ---------------------------------------------------------------- 读窗

def test_windows_from_facts():
    s = _store(*TOUCHING)
    assert occupancy_windows(s) == {"T1": (10.0, 20.0), "T2": (20.0, 23.0)}


def test_window_section_filter():
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_XY, 10, 20)")
    assert set(occupancy_windows(s, BC)) == {"T1"}
    assert set(occupancy_windows(s)) == {"T1", "T2"}


def test_legacy_three_ary_fact_is_ignored():
    """历史三元 `Occupies(T,S,10)` 不得被当成占用窗（不许猜）。"""
    s = _store("Occupies(T1, Section_BC, 10)", *TOUCHING)
    assert set(occupancy_windows(s)) == {"T1", "T2"}
    assert occupancy_windows(s)["T1"] == (10.0, 20.0)


# ---------------------------------------------------------------- 三类结论

def test_capacity_conflict():
    r = check_capacity_kb(_store(*OVERLAP), section=BC, capacity=1)
    assert r.status == "CONFLICT" and r.codes == ("space",)
    assert r.proof["peak"] == 2 and len(r.proof["pairs"]) == 1


def test_capacity_touching_is_fine():
    r = check_capacity_kb(_store(*TOUCHING), section=BC, capacity=1)
    assert r.status == "ENTAILED" and r.proof["peak"] == 1


def test_gap_violation():
    r = check_gap_kb(_store(*TOUCHING), section=BC, min_gap=2.0)
    # N17：证明里的标识改成"段标签"（同车多段才有区分度），单段时就是 `T1#1`
    assert r.status == "REFUTED" and r.proof["violations"] == [["T1#1", "T2#1", 0.0, 2.0]]


def test_gap_satisfied():
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 23, 30)")
    assert check_gap_kb(s, section=BC, min_gap=2.0).status == "ENTAILED"


# ---------------------------------------------------------------- 不许放行的情形

def test_open_end_is_not_judged():
    """端点未知 → NOT_APPLICABLE，绝不按"无上限"或"零时长"放行。"""
    s = _store("Occupancy(T1, Section_BC, 10, 20)",
               'Occupancy(T2, Section_BC, 20, "open")')
    r = check_capacity_kb(s, section=BC, capacity=1)
    assert r.status == "NOT_APPLICABLE" and r.codes == ("unbound",)
    assert r.proof["open_end_windows"] == ["T2"]
    g = check_gap_kb(s, section=BC, min_gap=2.0)
    assert g.status == "NOT_APPLICABLE"


def test_single_window_is_not_judged():
    s = _store("Occupancy(T1, Section_BC, 10, 20)")
    assert check_capacity_kb(s, section=BC, capacity=1).status == "NOT_APPLICABLE"


def test_multiple_sections_require_explicit_section():
    """两个区段混算会凭空造冲突：不给 section 就必须拒绝。"""
    s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_XY, 10, 20)")
    r = check_capacity_kb(s, section=None, capacity=1)
    assert r.status == "NOT_APPLICABLE" and r.proof["sections"] == ["Section_BC", "Section_XY"]
    assert check_capacity_kb(s, section=BC, capacity=1).status == "NOT_APPLICABLE"


# ---------------------------------------------------------------- 编译 → 库 → 约束 三段贯通

def test_compiled_open_window_blocks_capacity_conclusion():
    """只说了"自 10:00 起占用"、没说到几点结束 → 容量不得判。

    这是 N12 的 `Occupancy(..., "open")` 与 N13 的 KB 检查第一次真正接上：
    编译层不猜结束时刻，检查层也不拿"没有结束"当"永远占用"。
    """
    from tfm.compile import compile_text

    s = FactStore()
    for text in ("T1 自 10:00 起占用区段 B—C。", "T2 自 18:00 起占用区段 B—C。"):
        for fs in compile_text(text).facts:
            s.add(Fact.from_ast(parse(f"fact {fs.rstrip(';')};")[0].atom))
    r = check_capacity_kb(s, section=BC, capacity=1)
    assert r.status == "NOT_APPLICABLE" and r.codes == ("unbound",)
    assert r.proof["open_end_windows"] == ["T1", "T2"]
    assert "不得按无上限放行" in r.note


# ---------------------------------------------------------------- 两条路必须同结论

def _store_from_input(text: str) -> FactStore:
    """把题面里的 `fact ...;` 知识块入库（B2 的输入就是这么给的）。"""
    s = FactStore()
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("fact ") and line.endswith(";"):
            s.add(Fact.from_ast(parse(line)[0].atom))
    return s


@pytest.mark.parametrize("sid,capacity,min_gap", [    ("S-B2-01", 1, None),
    ("S-B2-02", 1, None),
    ("S-B2-03", 1, 2.0),
])
def test_kb_path_agrees_with_text_path(sid, capacity, min_gap):
    from bench import seeds

    seed = next(s for s in seeds.SEEDS if s["input_record"]["sample_id"] == sid)
    text = seed["input_record"]["input"]
    store = _store_from_input(text)
    text_res = check_text(text)
    if min_gap is None:
        kb_res = check_capacity_kb(store, section=BC, capacity=capacity)
        assert kb_res.kind == "capacity"
    else:
        kb_res = check_gap_kb(store, section=BC, min_gap=min_gap)
        assert kb_res.kind == "gap"
    assert kb_res.status == text_res.status, (sid, kb_res.status, text_res.status)
    assert kb_res.status == seed["gold"]["gold_status"]
