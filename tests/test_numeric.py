"""N5 测试：数值任务求解 + 复算机制。

重点不是"算得对"，而是**复算能不能抓住错**。所以专门有 `TestVerifyCatchesErrors`
用篡改过的结果去喂 `verify`——如果复算永远返回 True，那它就是装饰品。
"""

from __future__ import annotations

import pytest

from tfm.numeric import Quantity, parse_quantities, solve, verify, verified
from tfm.numeric.tasks import NumericResult

from bench import heldout_numeric


class TestUnits:
    def test_parse_order(self):
        qs = parse_quantities("延误 2 min、3 min、1.5 min")
        assert [q.value for q in qs] == [2.0, 3.0, 1.5]
        assert {q.unit for q in qs} == {"min"}

    def test_bare_number_is_ignored(self):
        assert parse_quantities("T1 在 K12+300 处，占用 10") == []

    def test_to_seconds(self):
        assert Quantity(10.0, "min", "10 min").in_seconds() == 600.0
        assert Quantity(1.5, "h", "1.5 h").in_seconds() == 5400.0
        assert Quantity(45.0, "s", "45 s").in_seconds() == 45.0

    def test_non_time_unit_rejected(self):
        with pytest.raises(ValueError):
            Quantity(1800.0, "veh/h", "1800 veh/h").in_seconds()


class TestSolve:
    def test_sum(self):
        r = solve("T1 依次产生延误 2 min、3 min、1.5 min。问：总延误是多少分钟？")
        assert (r.task, r.status, r.value) == ("sum", "ENTAILED", 6.5)

    def test_capacity_over(self):
        r = solve("某区段通行能力 1800 veh/h，需求 1950 veh/h。超出多少？")
        assert (r.status, r.value, r.diagnostics) == ("REFUTED", 150.0, ("numeric",))

    def test_capacity_under(self):
        r = solve("某区段通行能力 2400 veh/h，需求 2100 veh/h。超出多少？")
        assert (r.status, r.value) == ("ENTAILED", 0.0)

    def test_unit_convert_wrong(self):
        r = solve("任务要求列车在站停留 10 min。系统输出停留时间为 100 s。问：换算是否正确？")
        assert (r.status, r.value) == ("REFUTED", 600.0)

    def test_unit_convert_right(self):
        r = solve("任务要求列车在站停留 45 s。系统输出停留时间为 0.75 min。问：换算是否正确？")
        assert (r.status, r.value) == ("ENTAILED", 45.0)

    def test_milp_two_trains(self):
        r = solve("两列车 T1（计划 0 时进入，占用 10）与 T2（计划 5 时进入，占用 8）"
                  "先后通过同一单线区段，相邻占用最小间隔 2。求最小总延误（时间单位）。")
        assert (r.task, r.status, r.value) == ("milp_order", "ENTAILED", 7.0)
        assert r.proof["plan"] == [["T1", 0.0, 10.0], ["T2", 12.0, 20.0]]

    def test_milp_three_trains(self):
        r = solve("三列车 T1（计划 0 时进入，占用 6）、T2（计划 4 时进入，占用 5）、"
                  "T3（计划 1 时进入，占用 3）先后通过同一单线区段，相邻占用最小间隔 1。"
                  "求最小总延误（时间单位）。")
        assert r.value == pytest.approx(12.0)

    def test_under_specified(self):
        r = solve("请尽量减少总延误。")
        assert r.status == "NOT_APPLICABLE" and r.diagnostics == ("unbound",)
        assert r.proof["missing"]

    def test_milp_under_specified(self):
        """说"最小化总延误"但没给车——也是缺参数，不许自选模型。"""
        r = solve("求最小总延误。")
        assert r.status == "NOT_APPLICABLE" and r.task == "milp_order"

    def test_out_of_scope_numbers(self):
        r = solve("计算 3 加 5。")
        assert r.task == "none" and r.status == "NOT_APPLICABLE"


class TestVerifyCatchesErrors:
    """复算机制必须能被"喂错"触发，否则等于没做。"""

    def _base(self):
        return solve("两列车 T1（计划 0 时进入，占用 10）与 T2（计划 5 时进入，占用 8）"
                     "先后通过同一单线区段，相邻占用最小间隔 2。求最小总延误（时间单位）。")

    def test_good_result_passes(self):
        assert all(c.ok for c in verify(self._base()))

    def test_bad_value_caught(self):
        r = self._base()
        bad = NumericResult(r.task, r.status, 3.0, r.proof)
        assert not all(c.ok for c in verify(bad))

    def test_overlapping_plan_caught(self):
        r = self._base()
        bad_plan = [["T1", 0.0, 10.0], ["T2", 9.0, 17.0]]  # 间隔不足
        bad = NumericResult(r.task, r.status, 4.0, {**r.proof, "plan": bad_plan})
        names = [c.name for c in verify(bad) if not c.ok]
        assert "相邻占用最小间隔" in names

    def test_ready_violation_caught(self):
        r = self._base()
        bad_plan = [["T2", 0.0, 8.0], ["T1", 10.0, 20.0]]  # T2 计划 5 时才能进
        bad = NumericResult(r.task, r.status, 10.0, {**r.proof, "plan": bad_plan})
        names = [c.name for c in verify(bad) if not c.ok]
        assert "就绪时刻" in names

    def test_verified_degrades_on_bad_result(self):
        r = self._base()
        bad = NumericResult(r.task, r.status, 3.0, r.proof)
        assert "numeric" in verified(bad).diagnostics


class TestHeldoutNumeric:
    def test_all_heldout_pass(self):
        bad = []
        for text, status, value, task, _ in heldout_numeric.HELDOUT_NUMERIC:
            r = verified(solve(text))
            same_value = (r.value is None and value is None) or (
                r.value is not None and value is not None and abs(r.value - value) < 1e-6)
            if not (r.task == task and r.status == status and same_value):
                bad.append((text[:16], r.task, r.status, r.value))
        assert not bad, bad


class TestScaleGuard:
    """`n!` 超过上限必须拒答，而不是让调用方无限等待。"""

    def _text(self, n: int) -> str:
        jobs = "，".join(
            f"T{i + 1}（计划 {i} 时进入，占用 1）" for i in range(n))
        return jobs + f"，最小间隔 0。求总延误最小。"

    def test_eight_trains_still_solved(self):
        r = solve(self._text(8))
        assert r.task == "milp_order" and r.status == "ENTAILED"

    def test_nine_trains_refused_with_reason(self):
        r = solve(self._text(9))
        assert r.task == "milp_order"
        assert r.status == "NOT_APPLICABLE"
        assert "numeric" in r.diagnostics
        assert "362880" in r.proof.get("reason", ""), r.proof
