"""N30：问句里的时刻识别（D-38）的验收测试。

要钉住三件事：

1. **读得出**：`15 时` / `14:30` / `15 时半` / `下午 3 点` 都能变成数值；
2. **不瞎读**：`25 时`（24 小时制无此点）、`4 小时后`、`132 时` 一律 `None`；
3. **只在问句上生效**：陈述句里的时刻是内容不是语境，不能被当成 `as_of` 改变可见性。
"""

from __future__ import annotations

import pytest

from tfm.explain.answer import answer
from tfm.explain.timeparse import is_question, parse_time
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

BASE = ["HasTrainSpeed(T1, 100)",
        "Occupancy(T1, Section_BC, 8, 12)", "Occupancy(T1, Section_XY, 14, 18)",
        "SectionSpeedLimit(Section_BC, 120)", "SectionSpeedLimit(Section_XY, 80)"]


def _store() -> FactStore:
    s = FactStore()
    for t in BASE:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ---------------------------------------------------------------- 解析层

@pytest.mark.parametrize("text,expected", [
    ("15 时", 15.0),
    ("14:30", 14.5),
    ("14：30", 14.5),
    ("15 时半", 15.5),
    ("15 点半", 15.5),
    ("下午 3 点", 15.0),
    ("晚上 8 点", 20.0),
    ("傍晚 6 点", 18.0),
    ("凌晨 2 点", 2.0),
    ("上午 9 点", 9.0),
])
def test_reads_explicit_times(text, expected):
    tp = parse_time(text)
    assert tp is not None and tp.hour == expected


@pytest.mark.parametrize("text", [
    "4 小时后到",     # "小时" 是时长，不是时刻
    "一点",         # 中文数字不认
    "没有数字",
    "半小时后",
])
def test_refuses_to_guess(text):
    assert parse_time(text) is None


@pytest.mark.parametrize("text,expected", [
    ("25 时", 25.0),      # N31：本仓库刻度是数值小时，不设 24 上限
    ("132 时", 132.0),    # 三位数也照读（seeds 里确有 180 时/210 时）
    ("180 时", 180.0),
    ("210 时", 210.0),
])
def test_time_unit_is_not_a_24h_clock(text, expected):
    """刻度是"数值小时"而非"钟点"：本仓库 seeds 用 180 时表示跨日，不能被 24 掐掉。"""
    tp = parse_time(text)
    assert tp is not None and tp.hour == expected


def test_source_is_kept_for_audit():
    """读出的时刻要带原文片段：复核的人得能看见"凭什么填这个数"。"""
    assert parse_time("下午 3 点").source == "3 点"


def test_statement_is_not_a_question():
    assert is_question("T1 在 15 时占用 Section_BC") is False
    assert is_question("T1 在 15 时是否占用 Section_BC？") is True


# ---------------------------------------------------------------- 端到端

def test_question_time_drives_the_verdict():
    s = _store()
    q = "T1 速度记为 100 km/h，{}是否超速？"
    assert answer(q.format("9 时"), store=s).verdict == "ENTAILED"      # 在 BC，限 120
    assert answer(q.format("15 时"), store=s).verdict == "REFUTED"      # 在 XY，限 80
    assert answer(q.format("3 时"), store=s).verdict == "NOT_APPLICABLE"  # 不在轨道上


def test_time_shows_up_in_the_trace():
    a = answer("T1 速度记为 100 km/h，15 时是否超速？", store=_store())
    assert "time:as_of=15（题面「15 时」）" in a.trace
    assert "check:source=kb" in a.trace


def test_chinese_meridiem_flows_through():
    a = answer("T1 速度记为 100 km/h，下午 3 点是否超速？", store=_store())
    assert a.verdict == "REFUTED"
    assert "time:as_of=15" in " ".join(a.trace)


def test_no_time_in_question_keeps_old_behaviour():
    """回归：题面没有时刻时，行为与 N29 完全一致（保守取最严）。"""
    a = answer("T1 速度记为 100 km/h，是否超速？", store=_store())
    assert a.verdict == "REFUTED"
    assert not any(t.startswith("time:") for t in a.trace)


def test_explicit_argument_beats_the_text():
    a = answer("T1 速度记为 100 km/h，下午 3 点是否超速？", store=_store(), as_of=9)
    assert a.verdict == "ENTAILED"                       # 用 9 时（BC/120），不是题面的 15
    assert any(t == "time:as_of=9" for t in a.trace)


def test_statement_time_does_not_narrow_the_view():
    """陈述句里的时刻不触发自动 as_of：否则会顺手改掉事实可见性。"""
    a = answer("T1 在 15 时占用 Section_BC", store=_store())
    assert not any(t.startswith("time:") for t in a.trace)
