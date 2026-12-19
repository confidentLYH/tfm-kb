"""N53（D-68）：模糊阈值不能当硬阈值。

三类写法必须分清，混起来就会出两种错：

- **前置模糊**（`约 3`）：以前判「题面未给间隔值」——用户给了，系统说没给。
- **后置模糊**（`3 左右`）：以前**静默当成 3** 去证伪——把「约」当硬约束，会加强结论。
- **明确下界**（`3 以上` / `不少于 3`）：语义就是 ≥3，**可以**当硬阈值，不能一起拒掉。

另外 `约束` 里也有「约」，`左右两侧` 也可能出现——模糊词只在紧邻阈值时才生效。
"""

from __future__ import annotations

from tfm.check.core import check_text
from tfm.check.kb import check_gap_kb
from tfm.explain import answer
from tfm.explain.policy import action_for
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

BC = "Section_BC"


def _gap(head: str) -> str:
    return f"B—C 区段{head}。T1 占用 [0,10)，T2 占用 [12,20)，是否满足？"


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ---------------------------------------------------------------- 1 前置模糊
class TestVagueBefore:
    CASES = ("最小间隔约 3", "最小间隔大约 3", "最小间隔大概 3",
             "最小间隔将近 3", "约间隔 3", "间隔约 3 分钟")

    def test_all_are_vague_not_missing(self):
        for head in self.CASES:
            r = check_text(_gap(head))
            assert r.status == "NOT_APPLICABLE", head
            assert r.codes == ("vague_threshold",), head
            # 关键：不能再说「题面未给间隔值」——用户给了
            assert "未给" not in r.note, head

    def test_note_names_the_vague_word(self):
        r = check_text(_gap("最小间隔约 3"))
        assert "约" in r.note
        assert "结论会跟着翻" in r.note

    def test_slot_is_min_gap(self):
        r = check_text(_gap("最小间隔大约 3"))
        assert [s["slot"] for s in r.missing] == ["min_gap"]


# ---------------------------------------------------------------- 2 后置模糊
class TestVagueAfter:
    CASES = ("间隔 3 分钟左右", "间隔 3 分钟上下", "间隔 3 分钟前后",
             "最小间隔 3 多分钟", "最小间隔 3 余分钟")

    def test_all_are_vague(self):
        for head in self.CASES:
            r = check_text(_gap(head))
            assert r.codes == ("vague_threshold",), head

    def test_previous_behaviour_was_refuted(self):
        # 钉住这次的改动：以前「3 左右」会被当成硬阈值 3 直接证伪
        r = check_text(_gap("间隔 3 分钟左右"))
        assert r.status != "REFUTED"
        assert r.proof.get("min_gap") is None

    def test_range_is_its_own_wording(self):
        r = check_text(_gap("最小间隔 3 到 5 分钟"))
        assert r.codes == ("vague_threshold",)
        assert r.proof["vague"] == "区间"
        assert "区间" in r.note and "误报" in r.note

    def test_range_with_dash(self):
        assert check_text(_gap("最小间隔 3~5")).codes == ("vague_threshold",)


# ---------------------------------------------------------------- 3 明确下界不是模糊
class TestLowerBoundIsFine:
    def test_above(self):
        r = check_text(_gap("最小间隔 3 以上"))
        assert r.status == "REFUTED"
        assert r.proof["min_gap"] == 3

    def test_no_less_than(self):
        r = check_text(_gap("最小间隔不少于 3"))
        assert r.status == "REFUTED"

    def test_plain(self):
        for head in ("最小间隔 3", "最小间隔为 3", "至少间隔 3", "间隔≥3"):
            r = check_text(_gap(head))
            assert r.status == "REFUTED", head
            assert r.proof["min_gap"] == 3, head


# ---------------------------------------------------------------- 4 不误伤
class TestNoFalsePositive:
    def test_constraint_word_contains_yue(self):
        # 「约束」里也有「约」，不能因此拒判
        r = check_text("B—C 区段受约束的最小间隔 3。T1 占用 [0,10)，T2 占用 [12,20)，"
                       "是否满足？")
        assert r.status == "REFUTED"
        assert r.proof["min_gap"] == 3

    def test_left_right_elsewhere(self):
        r = check_text("B—C 区段左右两侧最小间隔 3。T1 占用 [0,10)，T2 占用 [12,20)，"
                       "是否满足？")
        assert r.status == "REFUTED"

    def test_vague_on_window_not_threshold(self):
        # 模糊词挂在占用窗上，阈值是确切的
        r = check_text("B—C 区段最小间隔 3。T1 占用 [0,10) 左右，T2 占用 [12,20)，是否满足？")
        assert r.status == "REFUTED"
        assert r.proof["min_gap"] == 3


# ---------------------------------------------------------------- 5 动作与渲染
class TestActionAndRender:
    def test_action_is_clarify(self):
        assert action_for(("vague_threshold",)) == "clarify"

    def test_answer_asks_for_exact_value(self):
        text = answer(_gap("最小间隔约 3")).text
        assert "确切" in text

    def test_prefix_word_not_in_span(self):
        # 已知限制：前置模糊词不在「阈值原文」里，文案靠 vague 字段点名
        r = check_text(_gap("最小间隔大约 3"))
        assert r.proof["vague"] == "大约"
        assert "大约" in r.note


# ---------------------------------------------------------------- 6 库路径不受影响
class TestKbUnaffected:
    def test_kb_threshold_is_structured(self):
        # 库里的阈值是 HasMinHeadway(sec, 3)，没有模糊语法，照常判
        s = _store("HasMinHeadway(Section_BC, 3)",
                   "Occupancy(T1, Section_BC, 0, 10)",
                   "Occupancy(T2, Section_BC, 12, 20)")
        r = check_gap_kb(s, section=BC)
        assert r.status == "REFUTED"
        assert r.proof["min_gap"] == 3
