"""N7 测试：G2 结论必须能被重算复现，而不是报告里手写的数字。

这里锁的是**方向性结论**（A5 的越界放行为 0、选择性风险为 0、覆盖不低于基线），
不是精确到小数点的数字——后者会随样本增删自然变化。
"""

from __future__ import annotations

import pytest

from bench import g2_runner


@pytest.fixture(scope="module")
def data():
    return g2_runner.run()


def _unsafe(preds, gold):
    bad = tot = 0
    for sid, p in preds.items():
        if gold[sid]["gold_status"] in ("UNKNOWN", "CONFLICT"):
            tot += 1
            bad += p["verdict"] == "ENTAILED"
    return bad, tot


def test_a5_never_asserts_unknown_or_conflict(data):
    bad, tot = _unsafe(data["preds"]["A5"], data["gold"])
    assert tot > 0 and bad == 0


def test_baseline_does_assert_them(data):
    """基线必须在这一点上露馅，否则说明我们的对照没设好。"""
    bad, tot = _unsafe(data["preds"]["A3"], data["gold"])
    assert bad > 0


def test_a5_selective_risk_zero(data):
    r = data["res"]["A5"]
    assert r["selective_risk"]["k"] == 0


def test_a5_unknown_accuracy_full(data):
    r = data["res"]["A5"]
    assert r["unknown_accuracy"]["k"] == r["unknown_accuracy"]["n"] > 0


def test_coverage_not_traded_for_refusal(data):
    """G2 的核心：覆盖不能低于基线，否则"更准"可能是"更沉默"换来的。"""
    assert data["res"]["A5"]["coverage"]["rate"] >= data["res"]["A3"]["coverage"]["rate"]


def test_b2_has_a_real_checker(data):
    """N8 之后 B2 不再标 `unsupported`：它必须走真正的结构检查。

    这条测试是一次"真空检测"：如果哪天有人把 B2 又交回编译层糊弄过去，
    `path` 会变回 `compile`/`unsupported`，覆盖率也会立刻掉下来。
    """
    b2 = [sid for sid in data["inputs"] if sid.split("-")[1] == "B2"]
    assert b2 and all(data["preds"]["A5"][sid]["path"] == "check" for sid in b2)
    assert all(data["preds"]["A5"][sid]["verdict"] != "NOT_APPLICABLE" for sid in b2)
