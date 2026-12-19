"""N28：超速判定的知识库路径（D-36）验收测试。

要点三条：

1. **题面给全时不进库**——否则"题面 120、库 130"会把能答的问题变成拒答；
2. **两个限速来源都是约束，取更严者**；同源多值仍是冲突，不取平均；
3. **"没查到"和"查了没有"必须分开说**（`proof["closed"]`），且都不判成"没超速"。
"""

from __future__ import annotations

import pytest

from tfm.check import check_speed_kb, check_text, sections_of
from tfm.check.speed import CONFLICT_CODE
from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse


def _f(text: str):
    return Fact.from_ast(parse(f"fact {text};")[0].atom)


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(_f(t))
    return s


BASE = ("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
        "SectionSpeedLimit(Section_BC, 120)",
        # N39（D-50）：库里的速度数不再默认当 km/h 读。不声明单位时，
        # 若「按 m/s 读」会翻转结论，检查层会拒判（`unit_ambiguous`）。
        # 因此这一组夹具必须先声明单位——这不是迁就实现，而是数据必须完备。
        'SpeedUnit(T1, "km/h")')


# ---------------------------------------------------------------- 解析与优先级

def test_section_limit_comes_from_kb_when_text_has_none():
    r = check_speed_kb(_store(*BASE), train="T1", text_speed=100)
    assert r.status == "ENTAILED"
    assert r.proof["limit_source"] == "kb" and r.proof["limit_kmh"] == 120


def test_text_limit_beats_kb():
    """题面说 90，库说 120 → 以题面为约束（题面是本次提问的上下文）。"""
    r = check_speed_kb(_store(*BASE), train="T1", text_speed=100, text_limit=90)
    assert r.status == "REFUTED"
    assert r.proof["limit_source"] == "text" and r.proof["limit_kmh"] == 90


def test_caller_limit_beats_text():
    r = check_speed_kb(_store(*BASE), train="T1", text_speed=100,
                       text_limit=90, limit=130)
    assert r.status == "ENTAILED"
    assert r.proof["limit_source"] == "caller" and r.proof["limit_kmh"] == 130


def test_speed_comes_from_kb_when_text_has_none():
    r = check_speed_kb(_store(*BASE), train="T1")
    assert r.status == "ENTAILED"
    assert r.proof["speed_kmh"] == 100 and r.proof["speed_source"] == "kb"


# ---------------------------------------------------------------- 两类限速取严

def test_two_limit_sources_take_the_stricter_one():
    s = _store(*BASE, "Limit(T1, 90)")
    r = check_speed_kb(s, train="T1", text_speed=100)
    assert r.status == "REFUTED"
    assert r.proof["limit_kmh"] == 90
    assert r.proof["binding_source"].startswith("Limit(T1")
    # 两个来源都要记下来，别让人以为只有一个
    assert r.proof["section_limit"] == 120 and r.proof["train_limit"] == 90


def test_single_source_does_not_invent_the_other():
    r = check_speed_kb(_store(*BASE), train="T1", text_speed=100)
    assert "train_limit" not in r.proof


def test_same_source_conflict_is_refused_not_averaged():
    s = _store("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
               "SectionSpeedLimit(Section_BC, 120)", "SectionSpeedLimit(Section_BC, 130)")
    r = check_speed_kb(s, train="T1", text_speed=110)
    assert r.status == "NOT_APPLICABLE" and CONFLICT_CODE in r.codes
    assert "不取平均" in r.note


def test_train_limit_conflict_is_refused():
    s = _store("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)", "Limit(T1, 90)",
               "Limit(T1, 110)")
    r = check_speed_kb(s, train="T1", text_speed=100)
    assert CONFLICT_CODE in r.codes


def test_multi_section_occupancy_takes_the_strictest():
    s = _store("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
               "Occupies(T1, Section_XY)", "SectionSpeedLimit(Section_BC, 120)",
               "SectionSpeedLimit(Section_XY, 80)")
    assert sections_of(s, "T1") == ["Section_BC", "Section_XY"]
    r = check_speed_kb(s, train="T1", text_speed=100)
    assert r.status == "REFUTED" and r.proof["limit_kmh"] == 80


# ---------------------------------------------------------------- 缺值：查不到 vs 没有

def test_missing_limit_without_closure_says_maybe_not_recorded():
    s = _store("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)")
    r = check_speed_kb(s, train="T1", text_speed=100, section="Section_BC")
    assert r.status == "NOT_APPLICABLE" and "unbound" in r.codes
    assert r.proof["closed"] is False
    assert "可能还有限速未录入" in r.note


def test_missing_limit_with_closure_says_there_is_none():
    s = _store("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
               "LimitsClosed(Section_BC)")
    r = check_speed_kb(s, train="T1", text_speed=100, section="Section_BC")
    assert r.status == "NOT_APPLICABLE" and "unbound" in r.codes
    assert r.proof["closed"] is True
    assert "不设限速" in r.note
    # 关键：不把"无限速"判成"未超速"
    assert r.status != "ENTAILED"


def test_closure_on_another_section_does_not_help():
    s = _store("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
               "LimitsClosed(Section_XY)")
    r = check_speed_kb(s, train="T1", text_speed=100, section="Section_BC")
    assert r.proof["closed"] is False


def test_missing_speed_is_reported_as_unbound():
    s = _store("Occupies(T1, Section_BC)", "SectionSpeedLimit(Section_BC, 120)")
    r = check_speed_kb(s, train="T1", text_limit=120)
    assert r.status == "NOT_APPLICABLE" and "unbound" in r.codes


# ---------------------------------------------------------------- 与文本路径的边界

def test_text_path_unchanged_when_no_store():
    r = check_text("T1 速度记为 132 km/h，限速 120 km/h，是否超速？")
    assert r.kind == "speed_unit" and r.status == "REFUTED"


def test_explain_uses_kb_only_when_text_is_incomplete():
    """题面给全 → 走文本路径；题面缺限速 → 走库。"""
    store = _store(*BASE)
    full = answer("T1 速度记为 132 km/h，限速 120 km/h，是否超速？", store=store)
    assert "check:source=text" in full.trace

    partial = answer("T1 速度记为 132 km/h，是否超速？", store=store)
    assert "check:source=kb" in partial.trace
    assert partial.verdict == "REFUTED"


def test_explain_reports_closed_world_distinction():
    store = _store("HasTrainSpeed(T1, 100)", "Occupies(T1, Section_BC)",
                   "LimitsClosed(Section_BC)")
    a = answer("T1 速度记为 100 km/h，是否超速？", store=store)
    assert a.verdict == "NOT_APPLICABLE"
    assert "不设限速" in a.text
