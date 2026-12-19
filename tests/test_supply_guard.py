"""N43（D-55）：补进来的值先过受理门槛。

两组验收：
- 抽数：年份、序号、编号不能被当成量（否则会**把结论方向带反**）；
- 域：容量正整、间隔非负、限速为正，不合格要拒收并说清理由，且能重问。
"""

from __future__ import annotations

import pytest

from tfm.bench.verifiable import TWO, _facts
from tfm.llm.dialog import (SUPPLY_REJECTS, ClarifySession, SupplyRejected,
                            _sentence, converse)

CAP_Q = "BC 区段容量上限若干，是否超容量？"
GAP_Q = "BC 区段最小间隔是多少，是否满足？"
SPEED_Q = "T1 速度记为 132 km/h，是否超速？"


def _session(q: str = CAP_Q) -> ClarifySession:
    s = ClarifySession(q, store=_facts(TWO))
    s.ask()
    return s


class TestQuantity:
    @pytest.mark.parametrize("raw,want", [
        ("2", "2"),
        ("出 3 列", "3"),
        ("2026 年大概是 2 列", "2"),          # 年份不是量
        ("第 3 号方案里是 2 列", "2"),        # 序号不是量
        ("3 号线说是 2 列", "2"),            # 编号不是量
    ])
    def test_noise_is_stripped(self, raw, want):
        assert _sentence("capacity", "BC", raw) == f"BC 区段容量为 {want}。"

    @pytest.mark.parametrize("raw", ["abc", "两列", "不知道", ""])
    def test_no_number(self, raw):
        with pytest.raises(SupplyRejected) as ei:
            _sentence("capacity", "BC", raw)
        assert ei.value.reason == "no_number"

    def test_chinese_numerals_still_rejected(self):
        """已知限制，钉在这里：中文数字不认，但**理由是对的**。"""
        with pytest.raises(SupplyRejected) as ei:
            _sentence("capacity", "BC", "两列")
        assert ei.value.reason == "no_number"


class TestDomain:
    @pytest.mark.parametrize("raw,reason", [
        ("0", "below_min"),
        ("-1", "below_min"),
        ("-3", "below_min"),
        ("0.5", "not_integer"),
        ("1.2", "not_integer"),
    ])
    def test_capacity_rejects(self, raw, reason):
        with pytest.raises(SupplyRejected) as ei:
            _sentence("capacity", "BC", raw)
        assert ei.value.reason == reason

    @pytest.mark.parametrize("raw", ["1", "2", "2026", "2.0"])
    def test_capacity_accepts(self, raw):
        assert "容量为" in _sentence("capacity", "BC", raw)

    def test_min_gap_zero_is_legal(self):
        """0 是合法值：不允许同时占用，不能说它非法。"""
        assert "最小间隔 0" in _sentence("min_gap", "BC", "0")

    def test_min_gap_negative_is_not(self):
        with pytest.raises(SupplyRejected) as ei:
            _sentence("min_gap", "BC", "-1")
        assert ei.value.reason == "below_min"

    def test_speed_zero_is_not(self):
        with pytest.raises(SupplyRejected) as ei:
            _sentence("speed_limit", "T1", "0")
        assert ei.value.reason == "below_min"

    def test_speed_fraction_is_ok(self):
        assert "限速 0.5" in _sentence("speed_limit", "T1", "0.5")


class TestTextSlots:
    def test_empty_text_is_rejected(self):
        for slot in ("topology", "section"):
            with pytest.raises(SupplyRejected) as ei:
                _sentence(slot, "BC", "   ")
            assert ei.value.reason == "no_text"

    def test_topology_kept_verbatim(self):
        assert "A—B、B—C" in _sentence("topology", None, "A—B、B—C")


class TestRejectionProtocol:
    def test_is_value_error(self):
        """`converse` 本来就 `except ValueError`，不能被这次改动打破。"""
        assert issubclass(SupplyRejected, ValueError)

    def test_reasons_are_closed_set(self):
        s = _session()
        for raw in ["abc", "-1", "0.5"]:
            with pytest.raises(SupplyRejected) as ei:
                s.supply(raw)
            assert ei.value.reason in SUPPLY_REJECTS

    def test_reject_does_not_inject(self):
        s = _session()
        before = s.question
        with pytest.raises(SupplyRejected):
            s.supply("-1")
        assert s.question == before
        assert all(t["role"] != "supply" for t in s.turns)

    def test_reject_is_recorded(self):
        s = _session()
        with pytest.raises(SupplyRejected):
            s.supply("0.5")
        last = s.turns[-1]
        assert last["role"] == "reject"
        assert last["reason"] == "not_integer"
        assert last["slot"] == "capacity"
        assert last["supplied"] == "0.5"

    def test_can_retry_after_reject(self):
        """拒收之后还能重答同一格——否则用户被卡死。"""
        s = _session()
        with pytest.raises(SupplyRejected):
            s.supply("-1")
        out = s.supply("1")
        assert out["verdict"] == "CONFLICT"
        assert [t["role"] for t in out["turns"]] == ["ask", "reject", "supply"]


class TestDirectionRegression:
    """N43 的核心回归：同一句话，旧行为把结论方向带反。"""

    def test_year_is_not_the_capacity(self):
        s = _session()
        out = s.supply("2026 年大概是 1 列")
        assert "容量为 1" in s.question.splitlines()[-1]
        assert out["verdict"] == "CONFLICT"        # 占用 2 列，容量 1 → 超容量
        assert out["verdict"] != "ENTAILED"

    def test_ordinal_is_not_the_capacity(self):
        s = _session()
        out = s.supply("第 3 号方案里是 1 列")
        assert out["verdict"] == "CONFLICT"


class TestConverse:
    def test_stops_on_reject_but_keeps_the_record(self):
        out = converse(CAP_Q, {"capacity": "-1"}, store=_facts(TWO))
        assert out["action"] == "clarify"                 # 没有硬凑一个值
        assert any(t["role"] == "reject" for t in out["turns"])

    def test_good_answer_still_converges(self):
        out = converse(CAP_Q, {"capacity": "1"}, store=_facts(TWO))
        assert out["verdict"] == "CONFLICT"

    def test_noise_answer_still_converges(self):
        out = converse(CAP_Q, {"capacity": "2026 年大概是 1 列"}, store=_facts(TWO))
        assert out["verdict"] == "CONFLICT"
