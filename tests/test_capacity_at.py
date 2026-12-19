"""N31：按时刻判容量（D-39）的验收测试。

要钉住的事：**"峰值几列"与"这一刻几列"是两个问题**，不能互相替代。
T1 占 [10,20)、T2 占 [12,16)、T3 占 [18,26)，容量 1：

- 峰值口径：峰值 2 → CONFLICT（这条线历史上堵过）；
- 11 时：只有 T1 → 1 列，不超；
- 15 时：T1+T2 → 2 列，超；
- 30 时：无人 → 0 列，但要说明"以占用窗记录完整为前提"。

另钉两条端点规则（与峰值口径故意不同）：`[10, 未知)` 覆盖 15 时算占用；
起点未知的畸形窗一票拒判。
"""

from __future__ import annotations

from tfm.check import check_capacity_kb, check_gap_kb
from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

BASE = ["Occupancy(T1, Section_BC, 10, 20)",
        "Occupancy(T2, Section_BC, 12, 16)",
        "Occupancy(T3, Section_BC, 18, 26)"]


def _store(*items) -> FactStore:
    s = FactStore()
    for t in (*BASE, *items):
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ---------------------------------------------------------------- 峰值 vs 时刻

def test_peak_and_instant_answer_different_questions():
    s = _store()
    assert check_capacity_kb(s, section="Section_BC", capacity=1).status == "CONFLICT"
    assert check_capacity_kb(s, section="Section_BC", capacity=1, as_of=11).status == "ENTAILED"


def test_instant_counts_only_windows_covering_that_moment():
    s = _store()
    r = check_capacity_kb(s, section="Section_BC", capacity=1, as_of=15)
    assert r.status == "CONFLICT"
    assert r.proof["count"] == 2
    assert {o["train"] for o in r.proof["occupied_by"]} == {"T1", "T2"}


def test_moment_with_nobody_says_so_with_its_caveat():
    s = _store()
    r = check_capacity_kb(s, section="Section_BC", capacity=1, as_of=30)
    assert r.status == "ENTAILED" and r.proof["count"] == 0
    assert r.proof["coverage"] == "none"
    assert "记录完整" in r.note


def test_half_open_boundary_is_respected():
    s = _store()
    # 20 是 T1 的右开端：此刻只有 T2 还在（12–16）→ 0 列；T3 也从 18 开始但它 18–26 覆盖 20
    r = check_capacity_kb(s, section="Section_BC", capacity=1, as_of=20)
    assert r.proof["count"] == 1 and {o["train"] for o in r.proof["occupied_by"]} == {"T3"}


# ---------------------------------------------------------------- 端点规则

def test_open_end_window_covers_the_moment():
    """峰值口径下开区间一票拒判；按时刻只看"在不在"，所以能判。"""
    s = _store('Occupancy(T4, Section_BC, 10, "open")')
    r = check_capacity_kb(s, section="Section_BC", capacity=3, as_of=15)
    assert r.proof["count"] == 3 and r.status == "ENTAILED"


def test_open_end_window_can_still_break_capacity():
    s = _store('Occupancy(T4, Section_BC, 10, "open")')
    r = check_capacity_kb(s, section="Section_BC", capacity=2, as_of=15)
    assert r.status == "CONFLICT" and r.proof["count"] == 3


def test_unknown_start_is_refused():
    s = FactStore()
    s.add(Fact.from_ast(parse("fact Occupancy(T1, Section_BC, 10, 20);")[0].atom))
    s.add(Fact.from_ast(parse('fact Occupancy(T2, Section_BC, "open", 20);')[0].atom))
    r = check_capacity_kb(s, section="Section_BC", capacity=2, as_of=15)
    assert r.status == "NOT_APPLICABLE" and r.codes == ("unbound",)


def test_section_is_required():
    s = _store()
    r = check_capacity_kb(s, section=None, capacity=1, as_of=15)
    assert r.status == "NOT_APPLICABLE" and "必须指定区段" in r.note


def test_no_windows_at_all_is_not_zero_occupancy():
    s = FactStore()
    r = check_capacity_kb(s, section="Section_BC", capacity=1, as_of=15)
    assert r.status == "NOT_APPLICABLE" and "无从判断" in r.note


def test_capacity_conflict_of_sources_still_refused_at_a_moment():
    s = _store("HasSectionCapacity(Section_BC, 1)", "HasSectionCapacity(Section_BC, 2)")
    r = check_capacity_kb(s, section="Section_BC", as_of=15)
    assert r.status == "NOT_APPLICABLE" and r.codes == ("threshold_conflict",)


# ---------------------------------------------------------------- 可见性

def test_future_knowledge_is_invisible_at_the_moment():
    s = FactStore()
    s.add(Fact.from_ast(parse("fact Occupancy(T1, Section_BC, 10, 20);")[0].atom))
    s.add(Fact.from_ast(parse("fact Occupancy(T2, Section_BC, 12, 16);")[0].atom,
                        t_known=99.0))
    r = check_capacity_kb(s, section="Section_BC", capacity=1, as_of=15)
    assert r.proof["count"] == 1          # T2 到 99 时才知道，15 时看不见
    assert r.status == "ENTAILED"


def test_gap_scope_only_narrows_visibility():
    s = _store()
    r = check_gap_kb(s, section="Section_BC", min_gap=1, as_of=15)
    assert r.proof["as_of"] == 15
    assert "不改变比较范围" in r.proof["as_of_scope"]
    assert r.proof["compared"] > 0


# ---------------------------------------------------------------- 端到端

def test_question_time_flows_into_capacity():
    s = _store()
    q = "BC 区段容量为 1，{}是否超容量？"
    assert answer(q.format("11 时"), store=s).verdict == "ENTAILED"
    assert answer(q.format("15 时"), store=s).verdict == "CONFLICT"
    assert answer(q.format(""), store=s).verdict == "CONFLICT"     # 无时刻 → 峰值口径
