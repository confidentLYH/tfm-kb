"""N10 测试：统一抽象不得改变任何判定。

最需要防的不是"分类错了"，而是"为了统一好看，把状态悄悄改了一点"。
所以这里既有分类表测试，也有**逐样本一致性**测试：适配前后 status 必须与 A5 原始判定一致。
"""

from __future__ import annotations

import pytest

from bench import semantics_runner
from tfm.check import check_text
from tfm.compile import compile_text
from tfm.gate import Verdict
from tfm.numeric import solve
from tfm.semantics import (
    CODE_GRADE,
    Claim,
    from_check,
    from_compiled,
    from_decision,
    from_numeric,
    profile,
)


class TestClaimBasics:
    def test_rejects_unknown_status(self):
        with pytest.raises(ValueError):
            Claim("x", "MAYBE")

    def test_determined(self):
        assert Claim("x", "ENTAILED").grade == "determined"
        assert Claim("x", "REFUTED").grade == "determined"
        assert Claim("x", "ENTAILED").determined

    def test_empty_diagnostics_on_unknown_is_unknown_grade(self):
        """没有诊断码的 UNKNOWN 是"真不确定"——这类最该被盯住。"""
        assert Claim("x", "UNKNOWN").grade == "unknown"


class TestGrade:
    @pytest.mark.parametrize("code,grade", [
        ("permission", "authority"),
        ("numeric", "compute"),
        ("timeout", "compute"),
        ("signature", "capability"),
        ("space", "capability"),
        ("negation", "capability"),
        ("unbound", "input"),
        ("syntax", "input"),
        ("time", "evidence"),
        ("evidence", "evidence"),
        ("rule", "evidence"),
    ])
    def test_code_to_grade(self, code, grade):
        assert Claim("x", "NOT_APPLICABLE", diagnostics=(code,)).grade == grade

    def test_every_contract_code_is_mapped(self):
        from bench.schema import DIAGNOSTICS

        assert DIAGNOSTICS <= set(CODE_GRADE)

    def test_precedence_authority_beats_evidence(self):
        assert Claim("x", "UNKNOWN", diagnostics=("time", "permission")).grade == "authority"

    def test_conflict_is_its_own_grade(self):
        """冲突不是拒答：它是检出了矛盾。混进拒答统计会让拒答率失真。"""
        assert Claim("x", "CONFLICT", diagnostics=("space",)).grade == "conflict"
        # 同一个码在不冲突的状态下仍是能力缺口——分类必须结合 status
        assert Claim("x", "NOT_APPLICABLE", diagnostics=("space",)).grade == "capability"


class TestAdapters:
    def test_compiled_roundtrip(self):
        c = compile_text("T1 红灯，不必停车。")
        got = from_compiled(c)
        assert got.status == c.status
        assert got.diagnostics == c.diagnostics
        assert got.origin == "compile"

    def test_numeric_keeps_value(self):
        r = solve("T1 速度记为 80 m/s，区段限速 80 km/h。")
        got = from_numeric(r)
        assert got.status == r.status and got.value == r.value

    def test_check_keeps_codes(self):
        r = check_text("区段 B—C 容量为 1。T1 占用 [10,20)，T2 占用 [18,23)。")
        got = from_check(r)
        assert got.status == r.status and got.diagnostics == r.codes

    def test_decision_accepts_enum(self):
        class _D:
            verdict = Verdict.UNKNOWN
            goal = "SpeedWarning(T1)"
            codes = ("time",)
            used = ("f1",)
            reason = "不在掌握内"

        got = from_decision(_D())
        assert got.status == "UNKNOWN" and got.grade == "evidence"

    def test_to_dict_contains_grade(self):
        d = from_compiled(compile_text("今天天气不错。")).to_dict()
        assert d["grade"] == "capability" and d["status"] == "NOT_APPLICABLE"


class TestProfile:
    def test_counts_and_shares(self):
        claims = [Claim("a", "ENTAILED"), Claim("b", "UNKNOWN", diagnostics=("time",)),
                  Claim("c", "UNKNOWN", diagnostics=("time",))]
        p = profile(claims)
        assert p["n"] == 3
        assert p["by_grade"] == {"determined": 1, "evidence": 2}
        assert p["grade_share"]["evidence"] == pytest.approx(2 / 3, abs=1e-4)
        assert p["cells"]["UNKNOWN/evidence"] == 2

    def test_empty(self):
        p = profile([])
        assert p["n"] == 0 and p["by_grade"] == {}


class TestConsistency:
    """统一层**不得改变**任何判定：逐样本核对适配前后的 status。"""

    def test_all_samples_keep_status(self):
        from bench import g2_runner

        rows = semantics_runner.claims_for_all()
        assert len(rows) == 90
        preds = g2_runner.run()["preds"]["A5"]
        mismatched = [(sid, c.status, preds[sid]["verdict"])
                      for sid, _, c in rows if c.status != preds[sid]["verdict"]]
        assert not mismatched, mismatched

    def test_every_claim_is_classified(self):
        rows = semantics_runner.claims_for_all()
        assert all(c.grade for _, _, c in rows)
        assert all(c.origin for _, _, c in rows)
