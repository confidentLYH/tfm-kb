"""N39：速度单位口径审计（D-50）验收测试。

被测的不是「算得准不准」，而是「**不知道单位时说不说不知道**」。

`HasTrainSpeed(T1, 30)` 里的 30 是 km/h 还是 m/s？
30 km/h 是慢车；30 m/s 是 108 km/h 的快车，限速 80 时结论从「未超」翻转成「超」。
旧版一律按 km/h 读，且 `proof` 里连一个字都不提这个假设——
答案写着「30 km/h 未超过限速 80 km/h」，读的人无从知道底下压着一个默认。
"""

from __future__ import annotations

import pytest

from tfm.check import check_speed_kb
from tfm.check.core import check_text
from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.numeric.units import SPEED_TO_KMH, speed_to_kmh
from tfm.semantics.caliber import audit_speed, declared_unit, declared_units
from tfm.tsrl import parse


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


#: 库里有速度也有区段限速，但**没有任何单位声明**
RAW = ("HasTrainSpeed(T1, 30)", "SectionSpeedLimit(Section_BC, 80)")


class TestUnitTable:
    def test_conversion_factors_are_registered_once(self):
        assert SPEED_TO_KMH["km/h"] == 1.0 and SPEED_TO_KMH["m/s"] == 3.6
        assert speed_to_kmh(30, "m/s") == pytest.approx(108.0)

    def test_unknown_unit_raises_instead_of_defaulting(self):
        with pytest.raises(ValueError):
            speed_to_kmh(30, "节")


class TestAudit:
    def test_declared_unit_gives_one_reading(self):
        cal = audit_speed(30, 80, declared="m/s")
        assert len(cal.readings) == 1 and cal.sensitive is False
        assert cal.chosen.verdict == "REFUTED" and cal.chosen.kmh == pytest.approx(108.0)

    def test_undeclared_and_conflicting_verdicts_are_sensitive(self):
        cal = audit_speed(30, 80)
        assert cal.sensitive is True and cal.chosen is None
        assert {r.verdict for r in cal.readings} == {"ENTAILED", "REFUTED"}

    def test_undeclared_but_same_verdict_is_not_sensitive(self):
        """20 无论按 km/h 还是 m/s 都不超 120，允许判，但 chosen 要能查。"""
        cal = audit_speed(20, 120)
        assert cal.sensitive is False
        assert cal.chosen.unit == "km/h" and cal.declared is None


class TestDeclaredUnits:
    def test_reads_speed_unit_fact(self):
        s = _store(*RAW, 'SpeedUnit(T1, "m/s")')
        assert declared_units(s, "T1") == ["m/s"]
        assert declared_unit(s, "T1") == "m/s"

    def test_two_declarations_are_not_picked_by_preference(self):
        s = _store(*RAW, 'SpeedUnit(T1, "m/s")', 'SpeedUnit(T1, "km/h")')
        assert declared_units(s, "T1") == ["m/s", "km/h"]
        assert declared_unit(s, "T1") is None  # 不挑一个当真相

    def test_unknown_unit_string_is_ignored(self):
        s = _store(*RAW, 'SpeedUnit(T1, "节")')
        assert declared_units(s, "T1") == []


class TestKbPath:
    def test_undeclared_unit_refuses_instead_of_defaulting(self):
        r = check_speed_kb(_store(*RAW), train="T1", section="Section_BC")
        assert r.status == "NOT_APPLICABLE"
        assert r.codes == ("unit_ambiguous",)
        cal = r.proof["speed_caliber"]
        assert cal["sensitive"] is True and cal["chosen_unit"] is None
        assert [x["verdict"] for x in cal["readings"]] == ["ENTAILED", "REFUTED"]

    def test_declared_m_s_flips_the_verdict_and_says_so(self):
        r = check_speed_kb(_store(*RAW, 'SpeedUnit(T1, "m/s")'), train="T1",
                           section="Section_BC")
        assert r.status == "REFUTED"
        assert "换算" in r.note and "108" in r.note

    def test_undeclared_but_insensitive_is_allowed_and_flagged(self):
        s = _store("HasTrainSpeed(T1, 20)", "SectionSpeedLimit(Section_BC, 120)")
        r = check_speed_kb(s, train="T1", section="Section_BC")
        assert r.status == "ENTAILED"
        assert r.proof["unit_assumed"] is True
        assert "未声明单位" in r.note and "结论相同" in r.note

    def test_conflicting_declarations_are_not_arbitrated(self):
        s = _store(*RAW, 'SpeedUnit(T1, "m/s")', 'SpeedUnit(T1, "km/h")')
        r = check_speed_kb(s, train="T1", section="Section_BC")
        assert r.status == "NOT_APPLICABLE" and r.codes == ("unit_conflict",)

    def test_caller_supplied_speed_is_not_audited(self):
        """调用方传的数就是 km/h——那是接口约定，不是数据里没写单位。"""
        r = check_speed_kb(_store(*RAW), train="T1", section="Section_BC", speed=100)
        assert r.status == "REFUTED"


class TestTextPath:
    def test_text_without_unit_and_sensitive_becomes_a_question(self):
        r = check_text("T1 速度记为 30，限速 80 km/h，是否超速？")
        assert r.status == "NOT_APPLICABLE" and r.codes == ("unit_ambiguous",)
        assert r.missing[0]["slot"] == "speed_unit"
        assert "km/h" in r.missing[0]["ask"] and "m/s" in r.missing[0]["ask"]

    def test_text_with_unit_is_judged(self):
        assert check_text("T1 速度记为 30 m/s，限速 80 km/h，是否超速？").status == "REFUTED"
        assert check_text("T1 速度记为 30 km/h，限速 80 km/h，是否超速？").status == "ENTAILED"

    def test_text_without_unit_but_insensitive_is_judged_with_a_caveat(self):
        r = check_text("T1 速度记为 20，限速 200 km/h，是否超速？")
        assert r.status == "ENTAILED"
        assert "按默认 km/h 读" in r.note


class TestEndToEnd:
    def test_answer_asks_for_the_unit_instead_of_guessing(self):
        """端到端：题面没写单位、两种读法结论相反 → 动作必须是 clarify。"""
        s = _store(*RAW)
        a = answer("BC 区段，T1 速度记为 30，是否超速？", store=s)
        assert a.action == "clarify"
        assert "单位" in a.text and "108" in a.text

    def test_answer_judges_once_unit_is_declared(self):
        s = _store(*RAW, 'SpeedUnit(T1, "m/s")')
        a = answer("BC 区段，T1 速度记为 30，是否超速？", store=s)
        assert a.action == "explain" and a.verdict == "REFUTED"
