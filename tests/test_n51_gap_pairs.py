"""N51（D-64）：间隔要按「全部跨车对」比，同车重叠不算满足。

两条硬约束：

1. **跳过同车对之后不能断链**。旧实现只比「按起点排序后的相邻对」，
   `T1#1 — T1#2 — T2` 这条链一跳过同车，`T1#1` 与 `T2` 就永远不比。
   `T1 [0,20)` 与 `T2 [21,30)` 实际间隔 1（要求 3），却被判「满足」——违规说成合规。
2. **同车两段重叠时不下结论**。间隔的前提是「每列车在区段内是一段连续占用」，
   前提不成立时只能说数据错，不能说均满足。
"""

from __future__ import annotations

from tfm.check.core import check_text
from tfm.check.kb import check_gap_kb
from tfm.explain import answer
from tfm.explain.policy import action_for
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json
from tfm.tsrl import parse

BC = "Section_BC"


def _gap(*windows: str, need: float = 3) -> str:
    return f"B—C 区段最小间隔 {need:g}。" + "".join(w + "，" for w in windows) + "是否满足？"


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ---------------------------------------------------------------- 1 全部跨车对
class TestAllCrossPairs:
    def test_three_windows_compare_three_pairs(self):
        r = check_text(_gap("T1 占用 [10,20)", "T2 占用 [21,23)", "T3 占用 [24,30)"))
        assert r.proof["compared"] == 3      # C(3,2)；旧实现只数 2

    def test_nested_layout_is_not_missed(self):
        # T1 把 T2、T3 整个包住：旧的「相邻」只看到 T1/T2 与 T2/T3
        r = check_text(_gap("T1 占用 [0,30)", "T2 占用 [5,10)", "T3 占用 [25,28)"))
        assert r.status == "REFUTED"
        assert r.proof["compared"] == 3
        assert {tuple(v[:2]) for v in r.proof["violations"]} == {("T1", "T2"), ("T1", "T3")}

    def test_far_pair_also_compared(self):
        # T1 与 T4 在排序上从不相邻，但它们的间隔只有 2
        r = check_text(_gap("T1 占用 [0,10)", "T2 占用 [11,13)", "T3 占用 [20,22)",
                            "T4 占用 [12,15)"))
        assert ("T1", "T4") in {tuple(v[:2]) for v in r.proof["violations"]}

    def test_same_train_pair_never_compared(self):
        r = check_text(_gap("T1 占用 [0,5)", "T1 占用 [6,7)"))
        assert r.proof["compared"] == 0
        assert r.proof["violations"] == []


# ---------------------------------------------------------------- 2 同车重叠
class TestSameTrainInGap:
    def test_overlap_with_room_elsewhere_is_not_satisfied(self):
        r = check_text(_gap("T1 占用 [0,20)", "T1 占用 [10,15)", "T2 占用 [40,50)"))
        assert r.status == "NOT_APPLICABLE"
        assert r.codes == ("same_train_overlap",)
        assert "均满足" not in r.note

    def test_overlap_with_violation_is_still_refuted(self):
        r = check_text(_gap("T1 占用 [0,20)", "T1 占用 [10,15)", "T2 占用 [21,30)"))
        assert r.status == "REFUTED"
        assert "space" in r.codes and "same_train_overlap" in r.codes

    def test_only_one_train_two_segments(self):
        r = check_text(_gap("T1 占用 [0,20)", "T1 占用 [10,15)"))
        assert r.status == "NOT_APPLICABLE"
        assert r.codes == ("same_train_overlap",)

    def test_disjoint_segments_still_entailed(self):
        r = check_text(_gap("T1 占用 [0,5)", "T1 占用 [10,15)", "T2 占用 [40,50)"))
        assert r.status == "ENTAILED"

    def test_slot_is_window_fix(self):
        r = check_text(_gap("T1 占用 [0,20)", "T1 占用 [10,15)", "T2 占用 [40,50)"))
        assert [s["slot"] for s in r.missing] == ["window_fix"]

    def test_overlap_recorded_in_proof(self):
        r = check_text(_gap("T1 占用 [0,20)", "T1 占用 [10,15)", "T2 占用 [40,50)"))
        assert r.proof["same_train_overlap"] == [["T1#1", "T1#2", 10.0, 15.0]]


# ---------------------------------------------------------------- 3 note 与 compared 对齐
class TestNoteMatchesCompared:
    def test_no_pair_says_no_comparison(self):
        r = check_text(_gap("T1 占用 [0,20)", "T1 占用 [10,15)"))
        assert "均满足" not in r.note

    def test_note_number_equals_compared(self):
        r = check_text(_gap("T1 占用 [0,5)", "T2 占用 [20,25)", "T3 占用 [30,40)"))
        assert f"{r.proof['compared']} 对跨车占用均满足" in r.note

    def test_old_says_two_but_compared_one(self):
        # 旧实现 note 说「2 对」而 compared 只有 1：这条钉住它不再发生
        r = check_text(_gap("T1 占用 [0,20)", "T1 占用 [10,15)", "T2 占用 [40,50)"))
        assert r.proof["compared"] not in (None, 0)
        assert str(r.proof["compared"]) in r.note


# ---------------------------------------------------------------- 4 库路径
class TestKbPath:
    def test_overlap_not_satisfied(self):
        s = _store("Occupancy(T1, Section_BC, 0, 20)", "Occupancy(T1, Section_BC, 10, 15)",
                   "Occupancy(T2, Section_BC, 40, 50)")
        r = check_gap_kb(s, section=BC, min_gap=3)
        assert r.status == "NOT_APPLICABLE"
        assert "same_train_overlap" in r.codes
        assert r.proof["compared"] == 2

    def test_overlap_with_violation_refuted(self):
        s = _store("Occupancy(T1, Section_BC, 0, 20)", "Occupancy(T1, Section_BC, 10, 15)",
                   "Occupancy(T2, Section_BC, 21, 30)")
        r = check_gap_kb(s, section=BC, min_gap=3)
        assert r.status == "REFUTED"
        assert "same_train_overlap" in r.codes

    def test_normal_still_entailed(self):
        s = _store("Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 20, 30)")
        r = check_gap_kb(s, section=BC, min_gap=3)
        assert r.status == "ENTAILED"
        assert "same_train_overlap" not in r.proof


# ---------------------------------------------------------------- 5 渲染与策略
class TestRenderAndPolicy:
    def test_answer_says_data_error_not_satisfied(self):
        text = answer(_gap("T1 占用 [0,20)", "T1 占用 [10,15)", "T2 占用 [40,50)")).text
        assert "同一列车不可能同时占两处" in text
        assert "均满足" not in text

    def test_policy_is_clarify(self):
        assert action_for(("same_train_overlap",)) == "clarify"

    def test_contract_asks_for_window(self):
        got = ask_json(_gap("T1 占用 [0,20)", "T1 占用 [10,15)", "T2 占用 [40,50)"))
        assert got["action"] == "clarify"
        assert [s["slot"] for s in got["clarify"]] == ["window_fix"]

    def test_violation_message_counts_cross_pairs(self):
        r = check_text(_gap("T1 占用 [0,20)", "T1 占用 [10,15)", "T2 占用 [21,30)"))
        assert "跨车占用间隔不足" in r.note
