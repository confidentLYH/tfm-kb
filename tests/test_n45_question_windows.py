"""N45 / D-58：题面写了占用窗，就以题面为准。

N14 定的是「库为准」——库里的 `Occupancy/4` 是登记记录，随手写的数字不可靠。
那条规则在「题面没写窗」时是对的；但题面自己写了窗，答的就必须是那组数据，
否则用户问 A、系统答 B，一句话也不说。

本文件钉住四件事：
1. 题面有窗 → 按题面算，`proof.occupancy_source == "question"`；
2. 题面与库**写法不同** → 加 `kb_disagrees`，并把库里的窗念出来；
3. 题面与库一致 → 不加码，别制造噪音；
4. 题面没窗 → 一切照旧（库为准，N14 不变）。

注意「写法不同」只比 `(车名, 起, 止)`，不比开闭——库窗没有开闭字段。
"""

from __future__ import annotations

import pytest

from tfm.check import check_capacity_kb, check_gap_kb
from tfm.check.core import Interval
from tfm.explain import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

# 库里：T1 10–20、T2 12–16（交叠，峰值 2）
OVERLAP = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 12, 16)")
# 库里：首尾相接（不交叠，峰值 1）
TOUCH = ("Occupancy(T1, Section_BC, 10, 15)", "Occupancy(T2, Section_BC, 15, 20)")

Q_DISJOINT_CAP1 = "T1 占用 [0,5)，T2 占用 [5,10)，B—C 区段容量为 1，是否超容量？"
Q_OVERLAP_CAP1 = "T1 占用 [0,10)，T2 占用 [5,15)，B—C 区段容量为 1，是否超容量？"


def _store(*facts: str) -> FactStore:
    s = FactStore()
    for f in facts:
        s.add(Fact.from_ast(parse(f"fact {f};")[0].atom))
    return s


def _capacity(*facts: str) -> FactStore:
    return _store(*facts, "HasSectionCapacity(Section_BC, 1)")


class TestQuestionWins:
    def test_disjoint_question_does_not_inherit_kb_overlap(self):
        """题面两段不重叠、库里两段重叠 → 按题面（峰值 1），不按库（峰值 2）。"""
        a = answer(Q_DISJOINT_CAP1, store=_capacity(*OVERLAP))
        assert a.verdict == "ENTAILED"
        assert "峰值 1" in a.text

    def test_overlapping_question_does_not_inherit_kb_touch(self):
        """反过来也要成立：题面重叠、库里不重叠 → 按题面判超容量。"""
        a = answer(Q_OVERLAP_CAP1, store=_capacity(*TOUCH))
        assert a.verdict == "CONFLICT"
        assert "峰值 2" in a.text

    def test_proof_records_occupancy_source(self):
        a = answer(Q_DISJOINT_CAP1, store=_capacity(*OVERLAP))
        assert a.detail["proof"]["occupancy_source"] == "question"

    def test_bounds_source_is_text_not_convention(self):
        """题面写了 `[0,5)`，开闭是原文；库窗才按半开约定。"""
        a = answer(Q_DISJOINT_CAP1, store=_capacity(*OVERLAP))
        assert set(a.detail["proof"]["bounds_source"].values()) == {"text"}

    def test_explicit_bracket_changes_peak(self):
        """`[0,5]` 与 `[5,10]` 在 5 那个时刻都在场——峰值 2，按半开写就不该算重叠。

        这条量的不是"能不能算"，而是"开闭有没有真的进算术"：`_peak` 走
        `Interval.covers`，闭端点会让相邻两段在端点处重叠。
        """
        closed = answer("T1 占用 [0,5]，T2 占用 [5,10]，B—C 区段容量为 1，是否超容量？",
                        store=_capacity(*OVERLAP))
        half = answer("T1 占用 [0,5)，T2 占用 [5,10)，B—C 区段容量为 1，是否超容量？",
                      store=_capacity(*OVERLAP))
        assert closed.verdict == "CONFLICT" and "峰值 2" in closed.text
        assert half.verdict == "ENTAILED" and "峰值 1" in half.text


class TestDisagreement:
    def test_marks_when_windows_differ(self):
        a = answer(Q_DISJOINT_CAP1, store=_capacity(*OVERLAP))
        assert "kb_disagrees" in a.codes

    def test_names_the_kb_windows(self):
        """不能只说「库里不同」，得说清库里是什么，用户才能判断谁对。"""
        a = answer(Q_DISJOINT_CAP1, store=_capacity(*OVERLAP))
        assert "10" in a.text and "20" in a.text
        assert "12" in a.text and "16" in a.text
        assert a.detail["proof"]["kb_windows"]

    def test_quiet_when_windows_match(self):
        """写法一致就不该出声——否则每道带窗的题都在喊狼来了。"""
        a = answer("T1 占用 [10,20)，T2 占用 [12,16)，B—C 区段容量为 2，是否超容量？",
                   store=_capacity(*OVERLAP))
        assert "kb_disagrees" not in a.codes
        assert a.detail["proof"]["occupancy_source"] == "question"

    def test_open_window_in_kb_does_not_block(self):
        """库里止未知，题面给了完整窗 → 按题面算，并说明库里那条不完整。"""
        a = answer("T1 占用 [0,5)，T2 占用 [5,10)，B—C 区段容量为 1，是否超容量？",
                   store=_capacity('Occupancy(T1, Section_BC, 10, "open")',
                                   "Occupancy(T2, Section_BC, 12, 16)"))
        assert a.verdict == "ENTAILED"
        assert "kb_disagrees" in a.codes


class TestKbStillUsedWhenNoQuestionWindows:
    def test_no_question_windows_uses_kb(self):
        a = answer("B—C 区段容量为 1，是否超容量？", store=_capacity(*OVERLAP))
        assert a.verdict == "CONFLICT"
        assert a.detail["proof"]["occupancy_source"] == "kb"
        assert a.detail["proof"]["source"] == "kb"

    def test_open_window_still_asks_when_question_silent(self):
        a = answer("B—C 区段容量为 1，是否超容量？",
                   store=_capacity('Occupancy(T1, Section_BC, 10, "open")',
                                   "Occupancy(T2, Section_BC, 12, 16)"))
        assert a.action == "clarify"


class TestMixedThreshold:
    def test_question_windows_with_kb_capacity(self):
        """题面给窗、库给容量：窗按题面，阈值按库。"""
        a = answer("T1 占用 [0,5)，T2 占用 [5,10)，B—C 区段是否超容量？",
                   store=_capacity(*OVERLAP))
        p = a.detail["proof"]
        assert p["occupancy_source"] == "question"
        assert p["capacity_source"] == "kb"
        assert a.verdict == "ENTAILED"


class TestUnsupportedMix:
    def test_as_of_with_question_windows_refuses(self):
        """「题面窗 + 某时刻」本层没做——不能悄悄把 as_of 丢掉答成峰值。"""
        a = answer("T1 占用 [0,5)，T2 占用 [5,10)，B—C 区段容量为 1，15 时是否超容量？",
                   store=_capacity(*OVERLAP))
        assert a.action == "refuse"
        assert "unsupported_mix" in a.codes

    def test_direction_aware_with_question_windows_refuses(self):
        """题面窗没有方向归属；按方向算就必须拒判，不能猜。"""
        r = check_capacity_kb(_capacity(*OVERLAP), section="Section_BC",
                              windows={"T1": Interval(0, 10, True, False),
                                       "T2": Interval(5, 15, True, False)},
                              direction_aware=True)
        assert r.status == "NOT_APPLICABLE"
        assert "direction_unknown" in r.codes


class TestGapPath:
    def test_gap_uses_question_windows(self):
        """间隔同理：题面两段间隔 5、库里两段贴在一起 → 按题面判不违规。"""
        a = answer("B—C 区段最小间隔为 2。T1 占用 [0,10)，T2 占用 [15,25)，是否满足？",
                   store=_store(*TOUCH, "HasMinHeadway(Section_BC, 2)"))
        assert a.verdict == "ENTAILED"
        assert a.detail["proof"]["occupancy_source"] == "question"
        assert "kb_disagrees" in a.codes

    def test_gap_kb_unchanged_without_windows(self):
        a = answer("B—C 区段最小间隔为 2，是否满足？",
                   store=_store(*TOUCH, "HasMinHeadway(Section_BC, 2)"))
        assert a.detail["proof"]["occupancy_source"] == "kb"


class TestSectionStillRequired:
    def test_windows_without_section_asks(self):
        r = check_capacity_kb(_capacity(*OVERLAP), section=None, capacity=1,
                              windows={"T1": Interval(0, 10, True, False)})
        assert r.status == "NOT_APPLICABLE"
        assert r.missing and r.missing[0]["slot"] == "section"


class TestBoundary:
    @pytest.mark.parametrize("text", [
        "T1 占用 [0,0)，T2 占用 [0,5)，B—C 区段容量为 1，是否超容量？",
        "T1 占用 [0,5)，T2 占用 [20,10)，B—C 区段容量为 1，是否超容量？",
    ])
    def test_broken_windows_fall_back_to_text_path(self, text):
        """空窗、写反窗不能算峰值，所以不当作「题面窗」传下去，仍走 N44 那条路。"""
        a = answer(text, store=_capacity(*OVERLAP))
        assert a.detail["proof"].get("occupancy_source") != "question"

class TestKindIsNotLeaked:
    """两条路径的拒判文案原来被插错了位置：capacity 的返回值一度 `kind="gap"`。

    这是靠人眼读 `detail.kind` 才发现的——所以钉死。
    """

    W = {"T1": Interval(0, 5, True, False), "T2": Interval(5, 10, True, False)}

    def test_capacity_keeps_its_kind(self):
        r = check_capacity_kb(_capacity(*OVERLAP), section="Section_BC", capacity=1,
                              as_of=15, windows=self.W)
        assert r.kind == "capacity"
        assert "unsupported_mix" in r.codes

    def test_gap_keeps_its_kind(self):
        r = check_gap_kb(_capacity("HasMinHeadway(Section_BC, 2)"),
                         section="Section_BC", min_gap=2, as_of=15, windows=self.W)
        assert r.kind == "gap"
        assert "unsupported_mix" in r.codes
