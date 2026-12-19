"""N40（D-51）：读法来源要能查出来。

N39 解决了「读法不确定时敢不敢停」，这一层解决「这个读法是从哪来的」：

- `text`：题面原文写的，可以逐字核对；
- `kb`：库内字段声明，要查库；
- `default`：什么都没有，用了默认读法——只能看约定；
- `convention`：结构里没有该字段（`Occupancy/4` 无开闭），按约定读。

三者可复核程度不同，压成一个 bool 就分不出来了。
"""

from __future__ import annotations

import pytest

from tfm.check.core import Interval, _bounds_tail, check_text
from tfm.semantics.caliber import (FROM_CONVENTION, FROM_DEFAULT, FROM_KB, FROM_TEXT,
                                   SOURCES, audit_speed)


class TestAuditSource:
    def test_text_declaration_is_text(self):
        cal = audit_speed(30, 80, declared="m/s", declared_from=FROM_TEXT)
        assert cal.source == FROM_TEXT
        assert "题面写明" in cal.note

    def test_kb_declaration_is_kb_by_default(self):
        cal = audit_speed(30, 80, declared="m/s")
        assert cal.source == FROM_KB
        assert "库内声明" in cal.note

    def test_no_declaration_is_default(self):
        cal = audit_speed(20, 120)
        assert cal.source == FROM_DEFAULT
        assert cal.declared is None

    def test_sensitive_has_no_chosen_but_still_marks_source(self):
        cal = audit_speed(30, 80)
        assert cal.sensitive is True
        assert cal.chosen is None
        assert cal.source == FROM_DEFAULT

    def test_source_lands_in_dict(self):
        d = audit_speed(30, 80, declared="m/s", declared_from=FROM_TEXT).as_dict()
        assert d["source"] == FROM_TEXT

    def test_sources_is_closed_set(self):
        assert set(SOURCES) == {"text", "kb", "default", "convention"}
        assert FROM_CONVENTION in SOURCES


class TestTextPathSource:
    """题面路径：写了单位记 text，没写记 default——不能都笼统说「已声明」。"""

    def test_unit_in_text_marks_text(self):
        got = check_text("T1 速度记为 30 m/s，限速 120 km/h，是否超速？")
        assert got.status == "ENTAILED"
        assert got.proof["speed_caliber"]["source"] == FROM_TEXT

    def test_no_unit_marks_default(self):
        got = check_text("T1 速度记为 20，限速 120 km/h，是否超速？")
        assert got.status == "ENTAILED"
        assert got.proof["speed_caliber"]["source"] == FROM_DEFAULT
        assert got.proof["unit_assumed"] is True

    def test_ambiguous_unit_still_has_default_source(self):
        got = check_text("T1 速度记为 30，限速 80 km/h，是否超速？")
        assert got.status == "NOT_APPLICABLE"
        assert "unit_ambiguous" in got.codes
        assert got.proof["speed_caliber"]["source"] == FROM_DEFAULT
        assert got.proof["speed_caliber"]["chosen_unit"] is None


class TestBoundsSource:
    def test_text_bounds_are_text(self):
        got = check_text("T1 占用 [10,20)，T2 占用 [12,16)，容量为 1，是否够用？")
        assert got.proof["bounds_source"] == {"T1": "text", "T2": "text"}
        assert got.proof["bounds"] == {"T1": "[10,20)", "T2": "[12,16)"}

    def test_text_note_says_text(self):
        got = check_text("T1 占用 (10,20]，T2 占用 [12,16)，容量为 1，是否够用？")
        assert "按题面括号计" in got.note
        assert "T1 (10,20]" in got.note

    def test_convention_note_does_not_claim_text(self):
        """库内窗没有开闭字段——这时说「按题面括号计」是错话：根本没有题面括号。"""
        iv = {"T1": Interval(10, 20, lc=True, rc=False, src="convention")}
        tail = _bounds_tail(iv)
        assert "约定" in tail and "题面括号计" not in tail

    def test_mixed_sources_says_both(self):
        iv = {"T1": Interval(10, 20, lc=True, rc=False, src="convention"),
              "T2": Interval(12, 16, lc=True, rc=True, src="text")}
        tail = _bounds_tail(iv)
        assert "库内窗按半开约定计" in tail and "T2 [12,16]" in tail

    def test_half_open_text_only_keeps_old_phrase(self):
        iv = {"T1": Interval(10, 20, lc=True, rc=False)}
        assert _bounds_tail(iv) == "（首尾相接不计交叠）"

    def test_default_interval_src_is_text(self):
        assert Interval(0, 5, lc=True, rc=False).src == "text"


class TestKbPathSource:
    """库路径：单位来自 `SpeedUnit` 声明 → kb；窗来自约定 → convention。"""

    @staticmethod
    def _store(*texts):
        from tfm.knowledge.facts import Fact, FactStore
        from tfm.tsrl import parse

        s = FactStore()
        for t in texts:
            s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
        return s

    def test_kb_declared_unit_is_kb(self):
        from tfm.check.speed import check_speed_kb

        store = self._store("HasTrainSpeed(T1, 30)", "SectionSpeedLimit(Section_BC, 80)",
                            'SpeedUnit(T1, "m/s")')
        got = check_speed_kb(store, train="T1", section="Section_BC", speed_unit=None)
        assert got.status == "REFUTED"
        assert got.proof["speed_caliber"]["source"] == FROM_KB

    def test_kb_capacity_bounds_are_convention(self):
        from tfm.check.kb import check_capacity_kb

        store = self._store("HasSectionCapacity(Section_BC, 2)",
                            "Occupancy(T1, Section_BC, 10, 20)",
                            "Occupancy(T2, Section_BC, 12, 16)")
        got = check_capacity_kb(store, section="Section_BC", as_of=None)
        srcs = got.proof["bounds_source"]
        assert set(srcs.values()) == {"convention"}
        assert len(srcs) == 2  # 两列车各一段（标签形如 `T1#1`）


@pytest.mark.parametrize("src", ["text", "kb", "default", "convention"])
def test_sources_are_all_usable(src):
    cal = audit_speed(10, 80, declared="km/h", declared_from=src)
    assert cal.source == src
    assert cal.chosen is not None
