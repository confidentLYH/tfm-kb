"""N32：结构检查的结论措辞（D-40）的验收测试。

背景：`verdict_zh("CONFLICT")` 是「知识自相矛盾」——这对守门器是对的（库里两条事实互相打脸），
但容量超限只是「同时占用超过容量」，数据本身完全一致。把约束违反说成数据矛盾，
读的人会去查数据，而不是去查调度。

这里同时钉住**不能改的部分**：`verdict_zh` 本身不变，守门器的 CONFLICT 仍说「知识自相矛盾」。
"""

from __future__ import annotations

from tfm.check.core import CheckResult
from tfm.explain.answer import answer
from tfm.explain.render import render_check, verdict_zh
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse


def _store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


TWO = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)")


# ---------------------------------------------------------------- 措辞

def test_capacity_conflict_is_not_called_a_contradiction():
    text = answer("BC 区段容量为 1，是否超容量？", store=_store(*TWO)).text
    assert "同时占用超过容量" in text
    assert "知识自相矛盾" not in text


def test_capacity_ok_says_it_stays_within_capacity():
    text = answer("BC 区段容量为 3，是否超容量？", store=_store(*TWO)).text
    assert "未超过容量" in text


def test_gap_violation_names_the_interval():
    text = answer("BC 区段最小间隔 3，是否满足？", store=_store(*TWO)).text
    assert "间隔约束被违反" in text
    assert "知识自相矛盾" not in text


def test_speed_violation_says_over_the_limit():
    text = answer("T1 速度记为 132 km/h，限速 120 km/h，是否超速？").text
    assert "超过限速" in text


def test_topology_refutation_is_about_the_declared_link():
    res = CheckResult("topology", "REFUTED", (), {"edge": ("A", "C"), "known_edges": []}, "")
    assert "连接关系不成立" in render_check(res)


def test_gate_conflict_wording_is_untouched():
    """守门器的 CONFLICT 仍是"知识自相矛盾"——那条语义没变，别顺手改掉。"""
    assert verdict_zh("CONFLICT") == "知识自相矛盾"


# ---------------------------------------------------------------- 时刻口径的呈现

def test_at_time_line_does_not_call_itself_a_peak():
    text = answer("BC 区段在 15 时容量为 1，是否超容量？", store=_store(*TWO)).text
    assert "判定时刻 15 时同时占用 2 列" in text
    # 说明行里"非历史峰值"是刻意写的对比，不算冒充峰值口径；这里只管"同时占用峰值"那行
    assert "同时占用峰值" not in text


def test_peak_mode_still_reports_peak():
    """回归：峰值口径的那行不能被时刻口径挤掉（B2 家族依赖它）。"""
    text = answer("BC 区段容量为 1，是否超容量？", store=_store(*TWO)).text
    assert "同时占用峰值 2" in text


def test_at_time_lists_who_is_there():
    text = answer("BC 区段在 15 时容量为 1，是否超容量？", store=_store(*TWO)).text
    assert "T1[10,20)" in text and "T2[12,16)" in text
