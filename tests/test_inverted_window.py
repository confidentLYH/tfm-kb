"""N37（D-45）：止端早于起端的占用窗不许被静默接受。

起因：N37 扩题库时写了一道"窗写反了"的题，期望"判不出来"，
实测却给出 ENTAILED。查明原因是 `read_windows` 只把**端点缺失**当畸形，
`20→10` 被当成正常窗送进 `_peak`；`_peak` 对 `(20, 10)` 产生"先减后加"的事件序，
那条占用既不计入峰值、又把计数压成负数，于是"一条窗写反了"静默变成"容量够用"。

这组测试钉住三件事：状态要认出来、算术要排除它、结论要明确说"这不合法"。
"""

from __future__ import annotations

import pytest

from tfm.check import check_capacity_kb, check_gap_kb
from tfm.explain import answer
from tfm.knowledge import FactStore
from tfm.knowledge.windows import INVERTED, read_windows, segments
from tfm.tsrl import parse


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(__import__("tfm.knowledge.facts", fromlist=["Fact"]).Fact.from_ast(
            parse(f"fact {t};")[0].atom))
    return s


OK_WIN = "Occupancy(T1, Section_BC, 0, 5)"
BAD_WIN = "Occupancy(T2, Section_BC, 20, 10)"


def test_inverted_state_is_named():
    wins = read_windows(_store(OK_WIN, BAD_WIN), "Section_BC")
    states = {w.train: w.state for w in wins}
    assert states["T2"] == INVERTED
    assert states["T1"] != INVERTED


def test_inverted_window_is_not_usable_but_still_listed():
    """不能静默消失：读的人要能看到"库里有一条窗是坏的"，而不是只看到 1 条窗。"""
    wins = read_windows(_store(OK_WIN, BAD_WIN), "Section_BC")
    assert len(wins) == 2
    bad = [w for w in wins if w.state == INVERTED][0]
    assert bad.usable is False
    assert (bad.start, bad.end) == (20.0, 10.0)


def test_segments_skip_inverted():
    segs = segments(_store(OK_WIN, BAD_WIN), "Section_BC")
    assert [s.train for s in segs] == ["T1"]


def test_capacity_refuses_instead_of_reporting_enough():
    res = check_capacity_kb(_store(OK_WIN, BAD_WIN), section="Section_BC", text_value=1)
    assert res.status == "NOT_APPLICABLE"
    assert "inverted_windows" in res.proof
    assert "止端早于起端" in res.note
    assert "T2 20→10" in res.note


def test_capacity_at_time_refuses_too():
    """时刻口径曾把逆序窗当"不在段内"（`20 <= 15 < 10` 恒假），比峰值口径更隐蔽。"""
    res = check_capacity_kb(_store(OK_WIN, BAD_WIN), section="Section_BC",
                            text_value=1, as_of=15)
    assert res.status == "NOT_APPLICABLE"
    assert "inverted_windows" in res.proof
    assert "在不在段内无从判断" in res.note


def test_gap_refuses_too():
    res = check_gap_kb(_store(OK_WIN, BAD_WIN), section="Section_BC", text_value=3)
    assert res.status == "NOT_APPLICABLE"
    assert "止端早于起端" in res.note


def test_end_to_end_is_clarify_not_explain():
    out = answer("BC 区段容量为 1，是否超容量？", store=_store(OK_WIN, BAD_WIN))
    assert out.action == "clarify"
    assert out.verdict == "NOT_APPLICABLE"
    assert "止端早于起端" in out.text


def test_open_window_message_does_not_mention_inverted():
    """两类失败不能混成一句话：open 要人补，inverted 要人改。"""
    res = check_capacity_kb(
        _store(OK_WIN, 'Occupancy(T2, Section_BC, 12, "open")'),
        section="Section_BC", text_value=1)
    assert res.status == "NOT_APPLICABLE"
    assert "端点未知" in res.note
    assert "止端早于起端" not in res.note
    assert "inverted_windows" not in res.proof


def test_normal_windows_unaffected():
    res = check_capacity_kb(
        _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)"),
        section="Section_BC", text_value=1)
    assert res.status == "CONFLICT"
    assert res.proof["peak"] == 2


@pytest.mark.parametrize("bad", ["Occupancy(T2, Section_BC, 20, 20)"])
def test_zero_length_window_keeps_current_behaviour(bad):
    """零长度窗（起 == 止）本轮**不改**：它不是数据错，只是空占用。

    这里把现状钉住，等真要改时测试会先红——免得"改一处、另一处悄悄变"。
    """
    wins = read_windows(_store(OK_WIN, bad), "Section_BC")
    assert {w.train: w.state for w in wins}["T2"] != INVERTED
