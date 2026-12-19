"""N8 测试：结构约束检查器的边界。

写得比较"抠"的原因：这一层全是区间算术和正则，错一个边界就整类判反，
而它的错误形式恰恰是"看起来很合理"（比如把首尾相接算成冲突）。
"""

from __future__ import annotations

import pytest

from tfm.check import check_text
from tfm.explain import answer


class TestCapacity:
    def test_overlap_exceeds_capacity(self):
        r = check_text("区段 B—C 容量为 1。T1 占用 [10,20)，T2 占用 [18,23)。")
        assert (r.kind, r.status) == ("capacity", "CONFLICT")
        assert r.proof["peak"] == 2
        assert r.proof["pairs"] == [["T1", "T2", 18.0, 20.0]]

    def test_touching_is_not_overlap(self):
        """半开区间：T2 从 20 起、T1 到 20 止，不算交叠。"""
        r = check_text("区段 B—C 容量为 1。T1 占用 [10,20)，T2 占用 [20,23)。")
        assert r.status == "ENTAILED"
        assert r.proof["pairs"] == []

    def test_peak_needs_full_sweep(self):
        """三条两两不交叠的区间可能同时叠加到 3——只做两两比较会漏。"""
        r = check_text("区段 A—B 容量为 2。T1 占用 [8,12)，T2 占用 [10,14)，T3 占用 [11,15)。")
        assert r.status == "CONFLICT" and r.proof["peak"] == 3

    def test_capacity_two_is_satisfied_by_two(self):
        r = check_text("区段 A—B 容量为 2。T1 占用 [8,12)，T2 占用 [10,14)，T3 占用 [14,16)。")
        assert r.status == "ENTAILED" and r.proof["peak"] == 2

    def test_one_interval_is_unbound(self):
        r = check_text("区段 A—B 容量为 1。T1 占用 [8,12)。")
        assert r.status == "NOT_APPLICABLE" and r.codes == ("unbound",)

    def test_degenerate_interval_dropped(self):
        """`[10,10)` 是空区间，不能因为它把峰值抬起来。"""
        r = check_text("区段 A—B 容量为 1。T1 占用 [10,10)，T2 占用 [10,20)，T3 占用 [30,40)。")
        assert r.status == "NOT_APPLICABLE" or r.status == "ENTAILED"


class TestGap:
    def test_violation(self):
        r = check_text("至少间隔 2 个时间单位。T1 占用 [10,20)，T2 占用 [20,23)。")
        assert (r.kind, r.status) == ("gap", "REFUTED")
        assert r.proof["violations"] == [["T1", "T2", 0.0, 2.0]]

    def test_equal_is_satisfied(self):
        r = check_text("至少间隔 0 个时间单位。T1 占用 [10,20)，T2 占用 [20,23)。")
        assert r.status == "ENTAILED"

    def test_compared_count_is_explicit(self):
        """必须能区分"没有违规"和"根本没比较"。"""
        r = check_text("至少间隔 1 个时间单位。T1 占用 [10,20)，T2 占用 [21,23)，T3 占用 [24,30)。")
        # N51（D-64）：比全部跨车对，3 条窗就是 C(3,2)=3 对（旧的「排序相邻」只数 2 对，
        # 会把 T1 与 T3 这对漏掉）
        assert r.proof["compared"] == 3 and r.status == "ENTAILED"

    def test_pair_compared_by_start_order_not_input_order(self):
        r = check_text("至少间隔 5 个时间单位。T2 占用 [20,23)，T1 占用 [10,20)。")
        assert r.status == "REFUTED"
        assert r.proof["violations"][0][:2] == ["T1", "T2"]


class TestTopology:
    def test_undefined_edge(self):
        r = check_text("运行区段：A—B、B—C。某列车申报在 B—D 区段运行。")
        assert (r.kind, r.status) == ("topology", "REFUTED")

    def test_edge_is_undirected(self):
        r = check_text("运行区段：A—B、B—C。某列车申报在 C—B 区段运行。")
        assert r.status == "ENTAILED"

    def test_no_known_edges_is_unbound(self):
        r = check_text("某列车申报在 B—D 区段运行。")
        assert r.status == "NOT_APPLICABLE" and r.codes == ("unbound",)


class TestSpeedUnit:
    def test_m_s_is_converted(self):
        r = check_text("T1 速度记为 80 m/s，区段限速 80 km/h。")
        assert (r.status, r.value) == ("REFUTED", 208.0)
        assert r.proof["value_kmh"] == 288.0

    def test_m_s_within_limit(self):
        r = check_text("T7 速度记为 30 m/s，区段限速 120 km/h。")
        assert r.status == "ENTAILED"

    def test_missing_limit_is_unbound(self):
        r = check_text("T1 速度记为 40 m/s。")
        assert r.status == "NOT_APPLICABLE" and r.codes == ("unbound",)


class TestBoundary:
    @pytest.mark.parametrize("text", [
        "T1 速度 132 km/h，限速 120 km/h，是否超速？",   # N4 over_speed
        "请尽量减少总延误。",                            # N5 优化题
        "今天天气不错。",                                # 域外
    ])
    def test_does_not_grab_other_layers(self, text):
        """这一层不能抢 N4/N5 的题，否则路由就乱了。"""
        r = check_text(text)
        assert r.kind == "none" and r.status == "NOT_APPLICABLE"

    def test_fullwidth_brackets(self):
        r = check_text("区段 B—C 容量为 1。T1 占用 ［10，20），T2 占用 ［18，23）。")
        assert r.status == "CONFLICT"

    def test_deterministic(self):
        s = "区段 B—C 容量为 1。T1 占用 [10,20)，T2 占用 [18,23)。"
        assert check_text(s) == check_text(s)


class TestAnswerIntegration:
    def test_capacity_question_is_answered_not_refused(self):
        a = answer("区段 B—C 容量为 1。T1 占用 [10,20)，T2 占用 [18,23)。是否存在资源冲突？")
        assert a.action == "explain" and a.route == "check"
        assert "资源容量" in a.text and "峰值 2" in a.text

    def test_unit_error_surfaces_the_conversion(self):
        a = answer("T1 速度记为 80 m/s，区段限速 80 km/h。问：是否超速？")
        assert a.action == "explain" and "288" in a.text and "208" in a.text

    def test_unbound_goes_to_clarify_not_guess(self):
        a = answer("某列车申报在 B—D 区段运行。")
        assert a.action == "clarify"
