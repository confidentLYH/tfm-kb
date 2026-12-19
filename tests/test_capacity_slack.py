"""N34：容量余量（D-42）的验收测试。

余量 = 容量 − 占用。0 是满员、负数是超员。
一句话必须钉死：**余量不是"可加车数"**——它只说瞬时空位，不说能不能塞进一整列车。
"""

from __future__ import annotations

from tfm.check import check_capacity_kb, check_text
from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

SEC = "Section_BC"
TWO = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)")


def _store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ---------------------------------------------------------------- 峰值口径

def test_slack_is_capacity_minus_peak():
    r = check_capacity_kb(_store(*TWO), section=SEC, capacity=3)
    assert r.status == "ENTAILED" and r.proof["peak"] == 2
    assert r.proof["slack"] == 1.0


def test_full_capacity_is_zero_slack():
    r = check_capacity_kb(_store(*TWO), section=SEC, capacity=2)
    assert r.status == "ENTAILED"
    assert r.proof["slack"] == 0.0


def test_over_capacity_is_negative_slack():
    r = check_capacity_kb(_store(*TWO), section=SEC, capacity=1)
    assert r.status == "CONFLICT"
    assert r.proof["slack"] == -1.0


def test_slack_keeps_the_fraction_of_a_float_capacity():
    """容量可以是非整数（人工给定），余量不许被截成整数。"""
    r = check_capacity_kb(_store(*TWO), section=SEC, capacity=2.5)
    assert r.proof["slack"] == 0.5


# ---------------------------------------------------------------- 时刻口径

def test_slack_follows_the_time_mode():
    """时刻口径下余量是"这一刻还剩几列"，与峰值口径可以不同——这是两个问题。"""
    s = _store(*TWO)
    at15 = check_capacity_kb(s, section=SEC, capacity=3, as_of=15)
    at30 = check_capacity_kb(s, section=SEC, capacity=3, as_of=30)
    assert at15.proof["slack"] == 1.0     # 15 时 2 列
    assert at30.proof["slack"] == 3.0     # 30 时 0 列


def test_time_mode_slack_is_negative_when_over():
    r = check_capacity_kb(_store(*TWO), section=SEC, capacity=1, as_of=15)
    assert r.status == "CONFLICT" and r.proof["slack"] == -1.0


# ---------------------------------------------------------------- 方向

def test_direction_slack_uses_the_per_direction_peak():
    s = _store(*TWO, 'Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "down")')
    both = check_capacity_kb(s, section=SEC, capacity=1)
    per_dir = check_capacity_kb(s, section=SEC, capacity=1, direction_aware=True)
    assert both.proof["slack"] == -1.0     # 混算 2 列
    assert per_dir.proof["slack"] == 0.0   # 每个方向各 1 列，满员但不超


# ---------------------------------------------------------------- 文本路径同一口径

def test_text_path_reports_the_same_slack():
    r = check_text("T1 占用 [10,20)，T2 占用 [12,16)，该区段容量为 3，是否超容量？")
    assert r.kind == "capacity" and r.proof["peak"] == 2
    assert r.proof["slack"] == 1.0


# ---------------------------------------------------------------- 不知道就没有余量

def test_no_slack_without_a_capacity():
    """容量来源不明时拒判，也就没有余量——不许拿 0 冒充"满员"。"""
    r = check_capacity_kb(_store(*TWO), section=SEC)
    assert r.status == "NOT_APPLICABLE"
    assert "slack" not in r.proof


# ---------------------------------------------------------------- 渲染

def test_render_says_how_many_columns_are_left():
    text = answer("BC 区段容量为 3，是否超容量？", store=_store(*TWO)).text
    assert "余量 1 列" in text
    assert "不等于可加开一列车" in text


def test_render_marks_full_and_over():
    full = answer("BC 区段容量为 2，是否超容量？", store=_store(*TWO)).text
    over = answer("BC 区段容量为 1，是否超容量？", store=_store(*TWO)).text
    assert "满员" in full
    assert "超员 1 列" in over
