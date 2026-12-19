"""N4 测试：模板编译器的行为边界。

两类断言分开写：
1. 归一化/抽取原语（可单测的部分）；
2. 端到端契约（状态、claims、可被 TSRL 解析器吃下）。
留出集只断言"至少 9/10"，并把失败的那条钉死为已知限制——不为了让数字好看去改模板。
"""

from __future__ import annotations

import pytest

from tfm.compile import compile_text, normalize, section_id, to_tsrl, train_id
from tfm.tsrl import parse

from bench import heldout_compile


class TestNormalize:
    def test_fullwidth_digits(self):
        assert normalize("速度１２３ km/h") == "速度123 km/h"

    def test_unit_variants(self):
        assert normalize("118 千米每小时") == "118 km/h"
        assert normalize("118 公里/小时") == "118 km/h"
        assert normalize("118 KMH") == "118 km/h"  # 只换单位串，不改大小写

    def test_whitespace(self):
        assert normalize("  A   B  ") == "A B"

    def test_idempotent(self):
        s = "T1 速度 118 km/h"
        assert normalize(normalize(s)) == normalize(s)


class TestPrimitives:
    @pytest.mark.parametrize("text,want", [
        ("T1 速度", "T1"), ("列车 T12 占用", "T12"), ("T 3 制动", "T3"), ("没有车号", None),
    ])
    def test_train_id(self, text, want):
        assert train_id(text) == want

    @pytest.mark.parametrize("text,want", [
        ("区段 B—C", "Section_BC"), ("B—C 区段", "Section_BC"),
        ("BC 区段", "Section_BC"), ("区段 A-B", "Section_AB"), ("无区段", None),
    ])
    def test_section_id(self, text, want):
        assert section_id(text) == want


class TestPatterns:
    def test_speed(self):
        c = compile_text("列车 T1 在 K12+300 处运行速度为 118 km/h。")
        assert c.status == "ENTAILED" and c.pattern == "speed"
        assert c.claims == (("HasTrainSpeed", "T1", 118.0),)
        assert c.diagnostics == ()

    def test_occupy(self):
        """D-21：占用拆两谓词——Occupies/2 时点态 + Occupancy/4 占用窗（止未知为 Open）。"""
        c = compile_text("T1 自 10:00 起占用区段 B—C。")
        assert c.status == "ENTAILED"
        assert c.claims == (("Occupies", "T1", "Section_BC"),
                            ("Occupancy", "T1", "Section_BC", 10.0, "open"))
        assert "Occupies(T1, Section_BC)" in c.facts

    def test_occupy_half_hour(self):
        c = compile_text("T5 从 8:30 开始占用 BC 区段。")
        occ = [cl for cl in c.claims if cl[0] == "Occupancy"][0]
        assert occ[3] == pytest.approx(8.5)

    def test_occupy_missing_clock_is_unbound(self):
        """缺起始时刻不猜 0：0 时占用与 10 时占用是两件不同的事。"""
        c = compile_text("T8 占用区段 A—B。")
        assert c.status == "NOT_APPLICABLE" and c.diagnostics == ("unbound",)
        assert c.claims == ()

    def test_must_stop(self):
        c = compile_text("红灯，T1 必须停车。")
        assert c.claims == (("MustStop", "T1"),)

    def test_must_stop_needs_subject(self):
        c = compile_text("所有列车遇红灯必须停车。")
        assert c.status == "NOT_APPLICABLE" and c.diagnostics == ("unbound",)

    def test_over_speed_entailed(self):
        c = compile_text("T1 速度 132 km/h，限速 120 km/h，是否超速？")
        assert c.status == "ENTAILED" and c.claims == (("SpeedWarning", "T1"),)

    def test_over_speed_refuted(self):
        c = compile_text("T1 速度 100 km/h，限速 120 km/h，是否超速？")
        assert c.status == "REFUTED"

    def test_change_track_is_signature_gap(self):
        """动作/意图类语义未实现，必须显式报缺口，不能硬凑谓词。"""
        c = compile_text("T1 计划在 C 站变更到发线。")
        assert c.status == "NOT_APPLICABLE" and c.diagnostics == ("signature",)
        assert c.claims == () and c.pattern == "change_track"

    def test_out_of_domain(self):
        c = compile_text("今天天气不错。")
        assert c.status == "NOT_APPLICABLE" and c.pattern == "none"
        assert c.diagnostics == ("signature",)


class TestContract:
    def test_status_vocabulary(self):
        for text in ("T1 速度 100 km/h", "瞎写一句", "T1 占用区段 A—B"):
            assert compile_text(text).status in {"ENTAILED", "NOT_APPLICABLE", "REFUTED"}

    def test_claims_imply_facts(self):
        for text in ("T1 速度 100 km/h", "T1 自 9:00 起占用区段 A—B", "红灯，T1 停车"):
            c = compile_text(text)
            assert bool(c.claims) == bool(c.facts)

    def test_deterministic(self):
        a = compile_text("T1 速度 132 km/h，限速 120 km/h，是否超速？")
        b = compile_text("T1 速度 132 km/h，限速 120 km/h，是否超速？")
        assert a == b

    def test_to_tsrl_parses(self):
        """产出的事实必须真的能被 TSRL 解析器吃下——否则编译器是自娱自乐。"""
        c = compile_text("T1 自 10:00 起占用区段 B—C。")
        stmts = parse(to_tsrl(c))
        assert len(stmts) == len(c.facts) == 3

    def test_expressible_flag(self):
        assert compile_text("T1 速度 100 km/h").expressible is True
        assert compile_text("变更到发线").expressible is False


class TestHeldout:
    def test_at_least_nine_of_ten(self):
        ok = 0
        for text, status, claims, _ in heldout_compile.HELDOUT:
            got = compile_text(text)
            same = {tuple(round(float(x), 6) if isinstance(x, (int, float)) else x for x in c)
                    for c in got.claims} == {tuple(c) for c in claims}
            ok += int(got.status == status and same)
        assert ok >= 9, f"留出集只对 {ok}/10"

    def test_known_gap_speed_without_trigger_word(self):
        """已知限制（不改）：不带「速度/时速」字样的数值句读不出。

        「T9 以 118 km/h 通过区段 B—C」是合法通报句式，v0.1 的 `_p_speed` 要求
        触发词存在，故落到 `none`。这是模板法的固有代价：要么放宽触发词（引入
        「K12+300 也是数字」的误抽），要么接受漏读。v0.1 选择后者并显式记录。
        """
        c = compile_text("T9 以 118 km/h 通过区段 B—C。")
        assert c.status == "NOT_APPLICABLE" and c.pattern == "none"


class TestNegation:
    """否定断言必须**拒答**，绝不能翻成正向事实（N4 §9 最危险的一条）。"""

    @pytest.mark.parametrize("text", [
        "T1 红灯，不必停车。",
        "T1 红灯，无需停车。",
        "T1 红灯，不用停车。",
    ])
    def test_no_stop_is_not_must_stop(self, text):
        c = compile_text(text)
        assert c.pattern == "must_stop"
        assert c.diagnostics == ("negation",)
        assert c.facts == (), "否定句绝不能产出正向事实"
        assert c.claims == ()

    def test_positive_must_stop_still_works(self):
        c = compile_text("T1 红灯，必须停车。")
        assert c.status == "ENTAILED" and c.facts == ("MustStop(T1)",)

    def test_negated_over_speed_is_not_asserted(self):
        c = compile_text("T1 速度 132 km/h，限速 120 km/h，未超速。")
        assert c.diagnostics == ("negation",) and c.facts == ()

    def test_negated_occupy_is_not_asserted(self):
        c = compile_text("T8 未占用区段 A—B。")
        assert c.diagnostics == ("negation",) and c.facts == ()

    def test_negation_maps_to_refusal(self):
        from tfm.explain import answer
        a = answer("T1 红灯，不必停车。")
        assert a.action == "refuse" and "不必停车" in a.text
