"""N50（D-63）：同一列车不能同时占两段。

一条基准：**数据自相矛盾只挡证成，不挡证伪**（与 D-60 同构）。
判错方向（把 1 列车说成超员）比不给结论更贵，所以这几组测试盯的是「有没有说错方向」。
"""

from __future__ import annotations

import pytest

from tfm.check.core import (
    _same_train_overlaps, _train_peak, _windows, check_text,
)
from tfm.check.kb import check_capacity_kb
from tfm.explain import answer
from tfm.explain.policy import action_for
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json
from tfm.tsrl import parse

BC = "Section_BC"


def _iv(text: str) -> dict:
    return {n: i for n, i, r in _windows(text) if r in ("normal", "point")}


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ---------------------------------------------------------------- 两个计数
class TestTrainPeak:
    def test_single_segment(self):
        assert _train_peak(_iv("T1 占用 [0,10]")) == 1

    def test_same_train_overlap_counts_once(self):
        # 一列车不能同时在两处：按列车算就是 1
        assert _train_peak(_iv("T1 占用 [0,10]，T1 占用 [3,8]")) == 1

    def test_same_train_disjoint_counts_once(self):
        assert _train_peak(_iv("T1 占用 [0,5]，T1 占用 [10,15]")) == 1

    def test_two_trains_overlap_counts_two(self):
        assert _train_peak(_iv("T1 占用 [0,10]，T2 占用 [3,8]")) == 2

    def test_empty(self):
        assert _train_peak({}) == 0

    def test_three_trains_same_instant(self):
        assert _train_peak(_iv("T1 占用 [0,10]，T2 占用 [0,10]，T3 占用 [0,10]")) == 3


class TestSameTrainOverlaps:
    def test_detects_overlap(self):
        got = _same_train_overlaps(_iv("T1 占用 [0,10]，T1 占用 [3,8]"))
        assert got == [("T1#1", "T1#2", 3.0, 8.0)]

    def test_ignores_cross_train(self):
        assert _same_train_overlaps(_iv("T1 占用 [0,10]，T2 占用 [3,8]")) == []

    def test_ignores_same_train_disjoint(self):
        assert _same_train_overlaps(_iv("T1 占用 [0,5]，T1 占用 [10,15]")) == []

    def test_detects_point_touch(self):
        # 点窗落在自己另一段内：同一时刻同一列车占两处
        got = _same_train_overlaps(_iv("T1 占用 [0,10]，T1 占用 [5,5]"))
        assert got == [("T1#1", "T1#2", 5.0, 5.0)]

    def test_single_window_no_pair(self):
        assert _same_train_overlaps(_iv("T1 占用 [0,10]")) == []


# ---------------------------------------------------------------- 文本路径
class TestTextPath:
    def test_overlap_is_not_over_capacity(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，是否超容量？")
        assert r.status == "NOT_APPLICABLE"
        assert r.codes == ("same_train_overlap",)
        assert "超过容量" not in r.note.replace("未超过容量", "")

    def test_two_peaks_are_both_recorded(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，是否超容量？")
        assert r.proof["peak"] == 2        # 按段
        assert r.proof["peak_trains"] == 1  # 按列车

    def test_slot_is_window_fix(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，是否超容量？")
        assert [s["slot"] for s in r.missing] == ["window_fix"]

    def test_slack_not_eaten_by_duplicate(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，是否超容量？")
        assert r.proof["slack"] == 0.0     # 1 列车占 1 个位置，余量没被吃掉

    def test_disjoint_segments_still_entailed(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,5]，T1 占用 [10,15]，是否超容量？")
        assert r.status == "ENTAILED"
        # N52（D-67）：`peak_trains` 改成恒写（相等时也要能确认口径）
        assert r.proof["peak_trains"] == 1

    def test_two_trains_no_extra_key(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,5]，T2 占用 [10,15]，是否超容量？")
        assert r.status == "ENTAILED"
        assert "same_train_overlap" not in r.proof
        # N52（D-67）：恒写；两条窗不重叠，同时占用峰值按段按列都是 1
        assert r.proof["peak_trains"] == 1

    def test_point_window_inside_own_segment(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [5,5]，是否超容量？")
        assert r.status == "NOT_APPLICABLE"
        assert "这一刻重合" in r.note

    def test_cross_train_over_is_still_conflict(self):
        # 证伪可只用部分证据：T1 与 T2 真的同时占了
        r = check_text("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，T2 占用 [4,9]，是否超容量？")
        assert r.status == "CONFLICT"
        assert "space" in r.codes
        assert "same_train_overlap" in r.codes  # 顺带说出数据矛盾
        assert r.proof["peak_trains"] == 2

    def test_conflict_message_counts_trains(self):
        r = check_text("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，T2 占用 [4,9]，是否超容量？")
        assert "峰值 2" in r.note  # 不是按段的 3


# ---------------------------------------------------------------- 渲染
class TestRendering:
    def test_text_says_data_contradiction(self):
        text = answer("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，是否超容量？").text
        assert "同一列车不可能同时占两处" in text
        assert "数据" in text

    def test_not_applicable_does_not_say_over_capacity(self):
        text = answer("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，是否超容量？").text
        # 「未超过容量」是合法否定；要挡的是「超过容量」「超员」这种**肯定**的错误结论
        assert "超过容量" not in text.replace("未超过容量", "")
        assert "超员" not in text

    def test_conflict_lists_both_numbers(self):
        text = answer("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，T2 占用 [4,9]，是否超容量？").text
        assert "同一列车重复占用" in text
        assert "按段算 3 段" in text and "按列车算 2 列" in text

    def test_cross_overlap_list_excludes_same_train(self):
        # 「交叠」一栏只列跨车，同车的另起一行，免得读成两列车相撞
        text = answer("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，T2 占用 [4,9]，是否超容量？").text
        head, _, same_line = text.partition("同一列车重复占用")
        assert "T1 第 1 段∩T1 第 2 段" not in head
        assert "T1 第 1 段∩T2" in head


# ---------------------------------------------------------------- 库路径
class TestKbPath:
    def test_same_train_overlap_not_applicable(self):
        s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 15, 25)")
        r = check_capacity_kb(s, section=BC, capacity=1)
        assert r.status == "NOT_APPLICABLE"
        assert "same_train_overlap" in r.codes
        assert r.proof["peak_trains"] == 1

    def test_disjoint_entailed(self):
        s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 20, 30)")
        r = check_capacity_kb(s, section=BC, capacity=1)
        assert r.status == "ENTAILED"

    def test_cross_train_conflict_keeps_codes(self):
        s = _store("Occupancy(T1, Section_BC, 10, 30)",
                   "Occupancy(T1, Section_BC, 15, 25)",
                   "Occupancy(T2, Section_BC, 16, 24)")
        r = check_capacity_kb(s, section=BC, capacity=1)
        assert r.status == "CONFLICT"
        assert "same_train_overlap" in r.codes
        assert r.proof["peak_trains"] == 2

    def test_slack_by_train(self):
        s = _store("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T1, Section_BC, 15, 25)")
        r = check_capacity_kb(s, section=BC, capacity=1)
        assert r.proof["slack"] == 0.0


# ---------------------------------------------------------------- 策略与契约
class TestPolicyAndContract:
    def test_action_is_clarify(self):
        assert action_for(("same_train_overlap",)) == "clarify"

    def test_action_beats_partial_witness(self):
        # 数据矛盾要排在「只看到几条」前面：改数据比补数据更根本
        assert action_for(("same_train_overlap", "partial_witness")) == "clarify"

    def test_contract_clarify_is_window_fix(self):
        got = ask_json("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，是否超容量？")
        assert got["action"] == "clarify"
        assert [s["slot"] for s in got["clarify"]] == ["window_fix"]

    def test_contract_answer_mentions_contradiction(self):
        got = ask_json("B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，是否超容量？")
        assert "同一列车" in got["answer"]
