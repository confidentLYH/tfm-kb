"""A4 消融的守门测试：它必须**真的**弱，否则整个归因是假的。

这类测试容易被写成"跑一遍看看"，那就等于没测。这里每条断言都钉住一个具体数字关系：

- A4 必须真的没有检查器（B2 覆盖 0），否则 A5 的 B2 增益来路不明；
- A4 必须真的泄漏（B3 上把不该知道的判成成立），否则"双时间有用"没证据；
- A4 必须**不比** A3′ 更安全（越界放行相等），否则"引擎自带安全"的说法就成立，
  而我们要证明的恰恰是它不成立。
"""

from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def data():
    from bench import g2_runner

    return g2_runner.run()


def _unsafe(data, cfg: str) -> int:
    gold = data["gold"]
    return sum(1 for sid, p in data["preds"][cfg].items()
               if gold[sid]["gold_status"] in ("UNKNOWN", "CONFLICT")
               and p["verdict"] == "ENTAILED")


class TestA4IsGenuinelyWeaker:
    def test_no_checker_on_b2(self, data):
        r = data["per"]["b2_constraint"]["A4"]
        assert r["coverage"]["k"] == 0

    def test_leaks_future_information_on_b3(self, data):
        gold = data["gold"]
        leaked = [sid for sid, p in data["preds"]["A4"].items()
                  if sid.startswith("S-B3") and p["verdict"] == "ENTAILED"
                  and gold[sid]["gold_status"] != "ENTAILED"]
        assert len(leaked) >= 9, leaked

    def test_swallows_conflict_on_b4(self, data):
        sid = "S-B4-02"
        assert data["gold"][sid]["gold_status"] == "CONFLICT"
        assert data["preds"]["A4"][sid]["verdict"] == "ENTAILED"
        assert data["preds"]["A5"][sid]["verdict"] == "CONFLICT"

    def test_authority_violation_on_b4(self, data):
        sid = "S-B4-04"
        assert data["gold"][sid]["gold_status"] == "UNKNOWN"
        assert data["preds"]["A4"][sid]["verdict"] == "ENTAILED"


class TestAttribution:
    def test_engine_does_not_reduce_unsafe_release(self, data):
        """核心归因：换成推理机不减少越界放行，减少它的是独立验证。"""
        assert _unsafe(data, "A4") == _unsafe(data, "A3") > 0
        assert _unsafe(data, "A5") == 0

    def test_a5_beats_a4_on_every_axis(self, data):
        a5, a4 = data["res"]["A5"], data["res"]["A4"]
        assert a5["coverage"]["rate"] >= a4["coverage"]["rate"]
        assert a5["selective_risk"]["rate"] <= a4["selective_risk"]["rate"]
        assert a5["frr"]["k"] <= a4["frr"]["k"]
        assert a5["unknown_accuracy"]["k"] >= a4["unknown_accuracy"]["k"]

    def test_a4_matches_a5_where_no_guarantee_is_needed(self, data):
        """A4 与 A5 在"不需要新增保证"的家族上必须完全一致，否则不是单因素消融。"""
        for task in ("b1_compile", "b5_numeric"):
            for sid, p in data["preds"]["A4"].items():
                if not sid.startswith({"b1_compile": "S-B1", "b5_numeric": "S-B5"}[task]):
                    continue
                assert p["verdict"] == data["preds"]["A5"][sid]["verdict"], sid

    def test_a3_is_not_manual_a3(self, data):
        """A3′ 在 B5 上完全无能力（0 覆盖），这证明它不是手册里"带等价检查"的 A3。"""
        assert data["per"]["b5_numeric"]["A3"]["coverage"]["k"] == 0
