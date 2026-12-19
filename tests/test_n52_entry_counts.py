"""N52（D-65/D-66/D-67）：间隔阈值的写法、同时占用与间隔不足、计数口径。

三组各管一件事，互不代替：

- A（D-65）：``最小间隔为 3`` / ``间隔是 3`` / ``间隔：3`` / ``间隔不少于 3`` 要认出来。
  旧实现把它们判成「题面未给间隔值」——用户给了，系统说他没给。
- B（D-66）：两段窗重叠时间隔是**负数**。负数不是「挨太近」，是「两车同时占着这一段」。
  措辞分开，``status`` 不变（容量允许时同区段共存是合法的）。
- C（D-67）：``peak`` 按段、``slack`` 按列车（N50），口径不同就必须写进证据。
  ``peak_trains`` 从「两数不等才写」改成恒写。
"""

from __future__ import annotations

from tfm.check.core import check_text
from tfm.check.kb import check_capacity_kb, check_gap_kb
from tfm.explain import answer
from tfm.explain.render import render_check
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

BC = "Section_BC"


def _gap(*windows: str, head: str = "最小间隔 3") -> str:
    return f"B—C 区段{head}。" + "".join(w + "，" for w in windows) + "是否满足？"


def _cap(*windows: str, capacity: int = 2) -> str:
    return (f"B—C 区段容量 {capacity}。" + "".join(w + "，" for w in windows)
            + "是否超容量？")


def _store(*texts: str) -> FactStore:
    s = FactStore()
    for t in texts:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ================================================================ A 阈值写法
class TestGapWording:
    """四种新写法都要取到 3；真实间隔 2，所以结论必须是 REFUTED。"""

    TWO = ("T1 占用 [0,10)", "T2 占用 [12,20)")

    def test_wei(self):
        r = check_text(_gap(*self.TWO, head="最小间隔为 3"))
        assert r.status == "REFUTED"
        assert r.proof["min_gap"] == 3

    def test_shi(self):
        r = check_text(_gap(*self.TWO, head="最小间隔是 3"))
        assert r.status == "REFUTED"
        assert r.proof["min_gap"] == 3

    def test_colon(self):
        r = check_text(_gap(*self.TWO, head="最小间隔：3"))
        assert r.status == "REFUTED"
        assert r.proof["min_gap"] == 3

    def test_bushao_yu(self):
        r = check_text(_gap(*self.TWO, head="间隔不少于 3"))
        assert r.status == "REFUTED"
        assert r.proof["min_gap"] == 3

    def test_fullwidth_equal(self):
        r = check_text(_gap(*self.TWO, head="最小间隔＝3"))
        assert r.status == "REFUTED"
        assert r.proof["min_gap"] == 3

    def test_old_forms_still_work(self):
        for head in ("最小间隔 3", "至少间隔 3", "最小间隔不低于 3", "间隔≥3"):
            r = check_text(_gap(*self.TWO, head=head))
            assert r.proof["min_gap"] == 3, head

    def test_recognised_wording_does_not_force_refute(self):
        # 放宽正则不能把所有题都判成违规：窗够时仍是 ENTAILED
        r = check_text(_gap("T1 占用 [0,10)", "T2 占用 [20,30)", head="最小间隔为 3"))
        assert r.status == "ENTAILED"

    def test_no_value_still_unbound(self):
        # 只写「最小间隔」不写数：必须还是「题面未给」，不能从别处吞一个数字
        r = check_text("B—C 区段的最小间隔是多少。T1 占用 [0,10)，T2 占用 [20,30)，"
                       "容量为 2，是否满足？")
        assert r.proof.get("reason") != "没有占用区间"

    def test_capacity_number_not_taken_as_gap(self):
        # 「容量为 1」里的 1 不能被当成间隔值
        r = check_text("B—C 区段容量 1。T1 占用 [0,10)，T2 占用 [12,20)，"
                       "最小间隔为 3，是否满足？")
        assert r.kind == "gap"
        assert r.proof["min_gap"] == 3


# ================================================================ B 重叠 != 间隔不足
class TestOverlapWording:
    def test_contained_is_overlap_not_headway(self):
        r = check_text(_gap("T1 占用 [0,20)", "T2 占用 [5,10)"))
        assert r.status == "REFUTED"
        assert [tuple(v[:2]) for v in r.proof["overlaps"]] == [("T1", "T2")]
        assert "tight" not in r.proof
        assert "同时占用" in r.note
        assert "这不是间隔不足而是同时占用" in r.note

    def test_partial_overlap(self):
        r = check_text(_gap("T1 占用 [0,12)", "T2 占用 [8,20)"))
        assert r.proof["overlaps"][0][2] == -4

    def test_tight_pair_is_not_overlap(self):
        r = check_text(_gap("T1 占用 [0,10)", "T2 占用 [11,20)"))
        assert [tuple(v[:2]) for v in r.proof["tight"]] == [("T1", "T2")]
        assert "overlaps" not in r.proof
        assert "间隔不足 3" in r.note

    def test_touching_pair_counts_as_tight(self):
        # 差 0：首尾相接仍小于 3，但不是「同时占用」
        r = check_text(_gap("T1 占用 [0,10)", "T2 占用 [10,20)"))
        assert "tight" in r.proof and "overlaps" not in r.proof

    def test_mixed_says_both(self):
        r = check_text(_gap("T1 占用 [0,20)", "T2 占用 [5,10)", "T3 占用 [21,30)"))
        assert len(r.proof["overlaps"]) == 1
        assert len(r.proof["tight"]) == 1
        assert "另有 1 对间隔不足 3" in r.note

    def test_status_and_codes_unchanged(self):
        # 重叠不升级成 CONFLICT：容量允许时同区段共存是合法的
        r = check_text(_gap("T1 占用 [0,20)", "T2 占用 [5,10)"))
        assert r.status == "REFUTED"
        assert r.codes == ("space",)

    def test_render_splits_two_lines(self):
        text = answer(_gap("T1 占用 [0,20)", "T2 占用 [5,10)")).text
        assert "同时占用（不是间隔不足）" in text
        # N56（D-71）：这里的数改成**真实同时占用长度** 5。
        # 旧断言写的是 15——那是「间隔的负值」（5−20=−15），T2 整段落在 T1 里时
        # 它比真实重叠大 3 倍。当时这条断言把错误数字钉成了"正确"。
        assert "重叠 5" in text

    def test_conclusion_line_says_overlap_not_headway(self):
        # 结论句也得分开：全靠交叠时说「间隔不足」，与正文自相矛盾
        text = render_check(check_text(_gap("T1 占用 [0,20)", "T2 占用 [5,10)")))
        assert "存在同时占用同一区段的占用对，间隔约束被违反（不是间隔不足）" in text

    def test_render_tight_line(self):
        text = render_check(check_text(_gap("T1 占用 [0,10)", "T2 占用 [11,20)")))
        assert "间隔不足：T1→T2 实际 1" in text


# ================================================================ C 计数口径
class TestCounts:
    def test_peak_trains_always_present(self):
        r = check_text(_cap("T1 占用 [0,10)", "T2 占用 [5,15)"))
        assert r.proof["peak"] == 2
        assert r.proof["peak_trains"] == 2
        assert r.proof["slack_basis"] == "trains"

    def test_same_train_overlap_two_numbers(self):
        r = check_text(_cap("T1 占用 [0,10)", "T1 占用 [3,8)", capacity=1))
        assert r.status == "NOT_APPLICABLE"
        assert r.proof["peak"] == 2          # 按段
        assert r.proof["peak_trains"] == 1   # 按列车

    def test_single_window_has_basis(self):
        r = check_text("B—C 区段容量 1，T1 占用 [0,10]，只有这一列车，是否超容量？")
        assert r.proof["peak_trains"] == 1
        assert r.proof["slack_basis"] == "trains"

    def test_slack_is_capacity_minus_trains(self):
        r = check_text(_cap("T1 占用 [0,10)", "T1 占用 [3,8)", "T2 占用 [4,6)"))
        assert r.proof["slack"] == r.proof["capacity"] - r.proof["peak_trains"]

    def test_kb_capacity_has_peak_trains(self):
        s = _store("HasSectionCapacity(Section_BC, 2)",
                   "Occupancy(T1, Section_BC, 0, 10)",
                   "Occupancy(T2, Section_BC, 5, 15)")
        r = check_capacity_kb(s, section=BC)
        assert r.proof["peak_trains"] == 2
        assert r.proof["slack_basis"] == "trains"

    def test_kb_direction_path_has_peak_trains(self):
        # 方向口径走的是另一条分支（按方向分组取最大），也要恒写这两个键
        s = _store("HasSectionCapacity(Section_BC, 1)",
                   "Travels(T1, Section_BC, \"up\")", "Travels(T2, Section_BC, \"up\")",
                   "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)")
        r = check_capacity_kb(s, section=BC, direction_aware=True)
        # 两个方向都出现（没车的方向记 0），取最大值作为峰值
        assert r.proof["peak_by_direction"] == {"up": 2, "down": 0}
        assert r.proof["peak_trains"] == 2
        assert r.proof["slack_basis"] == "trains"

    def test_render_uses_trains(self):
        text = render_check(check_text(_cap("T1 占用 [0,10)", "T1 占用 [3,8)",
                                          capacity=1)))
        assert "按列车算 1 列" in text


# ================================================================ 两条路说一样的话
class TestKbParity:
    def test_kb_gap_also_splits_overlap(self):
        s = _store("Occupancy(T1, Section_BC, 0, 20)",
                   "Occupancy(T2, Section_BC, 5, 10)")
        r = check_gap_kb(s, section=BC, min_gap=3)
        assert r.status == "REFUTED"
        assert len(r.proof["overlaps"]) == 1
        assert "同时占用" in r.note

    def test_kb_tight_pair(self):
        s = _store("Occupancy(T1, Section_BC, 0, 10)",
                   "Occupancy(T2, Section_BC, 11, 20)")
        r = check_gap_kb(s, section=BC, min_gap=3)
        assert "tight" in r.proof and "overlaps" not in r.proof
        assert "间隔不足 3" in r.note
