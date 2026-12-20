"""N6 测试：动作策略、渲染可追溯性、有界修复的三道闸门。

原则：N6 不测"答得对不对"（那是 N1–N5），只测"该不该说、说到什么程度"。
"""

from __future__ import annotations

import pytest

from tfm.explain import answer, action_for, render_decision
from tfm.explain.policy import CODE_POLICY, PRECEDENCE
from tfm.explain.render import verdict_zh
from tfm.gate import Verdict
from tfm.gate.verdict import Decision, Finding

from bench import n6_scenarios


class TestPolicy:
    def test_empty_codes_means_explain(self):
        assert action_for(()) == "explain"

    def test_permission_beats_unbound(self):
        assert action_for({"unbound", "permission"}) == "refuse"

    def test_numeric_beats_unbound(self):
        assert action_for({"unbound", "numeric"}) == "refuse"

    def test_signature_refuses(self):
        assert action_for({"signature"}) == "refuse"

    def test_unbound_clarifies(self):
        assert action_for({"unbound"}) == "clarify"

    def test_every_code_has_policy(self):
        from tfm.gate import CODES

        assert set(CODES) <= set(CODE_POLICY)
        assert set(CODES) <= set(PRECEDENCE)
        # 编译层独有码：gate 不产出它，但必须有动作，否则会落到"没有可交付的结论"
        # 这种含糊措辞上（N8 实测踩到）。这里把差额写死，新增码必须显式登记。
        # N21：`threshold_conflict` 是检查层独有码（库内阈值互相矛盾），同样必须登记动作。
        # N39：`unit_ambiguous` / `unit_conflict` 也是检查层独有码（口径不明/口径自相矛盾）。
        # N40：`inverted` 是文本路径独有码（占用窗端点写反）。
        # N44：`empty_window` 同理（窗起止相同且端点开，空窗曾被说成缺窗）。
        # N45：`kb_disagrees` 只是依据提示（题面窗与库窗写法不同），动作是 explain 而非拒判。
        # N46：`partial_occupancy` 是"只按 1 条占用窗判"的边界提示，动作也是 explain。
        # N47：`partial_witness` 是"已见的那几条就足以违反"的边界提示，动作也是 explain。
        # N53：`vague_threshold` 是检查层独有码（阈值是模糊说法），动作 clarify。
        # N50：`same_train_overlap` 是检查层独有码（同一列车两段重叠），动作 clarify。
        # N112：`reversed` 是数值重叠题独有码（窗写反，止 < 起），动作 refuse 并在拒答里说清。
        assert set(PRECEDENCE) - set(CODES) == {
            "reversed",
            "negation", "threshold_conflict", "unit_ambiguous", "unit_conflict",
            "inverted", "empty_window", "kb_disagrees", "unsupported_mix",
            "partial_occupancy", "partial_witness", "same_train_overlap",
            "vague_threshold", "direction_unknown", "direction_malformed",
            # N60（D-75）：口径自相矛盾是检查层独有码（题面既要求按方向又要求不按方向）。
            # N61（D-76）：两层否定读不准，同族（同样是检查层独有、同样问口径）。
            "direction_scope_conflict", "direction_scope_ambiguous",
            # N62（D-77）：只算一个方向但那一侧一条占用窗都没有，同族（检查层独有、问占用）。
            "direction_filter_empty",
            # N63（D-78）：一句「只算上行」、一句「不把上行算进来」，两种读法结论相反。
            "direction_filter_conflict",
            # N64（D-79）：说了「先不管 / 放一边」，但读不出剔除哪一侧——问一句，不猜。
            "direction_filter_unclear"}

    def test_negation_refuses_not_clarifies(self):
        assert action_for({"negation"}) == "refuse"
        assert action_for({"negation", "unbound"}) == "refuse"


class TestRender:
    def test_verdict_enum_rendered(self):
        assert verdict_zh(Verdict.ENTAILED) == "可证成立"
        assert verdict_zh("REFUTED") == "可证不成立"

    def test_evidence_is_readable(self):
        d = Decision(Verdict.ENTAILED, "Occupies(T1)", used=("f1",))
        text = render_decision(d)
        assert "可证成立" in text or "ENTAILED" in text

    def test_unknown_carries_scope_note(self):
        d = Decision(Verdict.UNKNOWN, "X")
        text = render_decision(d)
        assert "不知道" in text or "证据不足" in text


class TestScenarios:
    def test_all_scenarios_pass(self):
        bad = [r["name"] for r in n6_scenarios.run_all() if not r["ok"]]
        assert not bad, bad

    def test_repair_happens_at_most_once(self):
        rows = {r["name"]: r for r in n6_scenarios.run_all()}
        assert rows["s1-超速成立"]["attempts"] == 1
        assert all(r["attempts"] <= 1 for r in rows.values())

    def test_self_justify_guard(self):
        rows = {r["name"]: r for r in n6_scenarios.run_all()}
        s3 = rows["s3-自证不得改判"]
        assert s3["action"] == "clarify" and "guard:self-justify" in s3["trace"]

    def test_numeric_missing_params_clarifies(self):
        """首版把"参数不足"渲染成结论，这是实测抓到的错。"""
        rows = {r["name"]: r for r in n6_scenarios.run_all()}
        assert rows["s7-数值缺参"]["action"] == "clarify"
        assert "时间范围" in rows["s7-数值缺参"]["text"]


class _FakeGate:
    """替换 Gate，专测"越权必须拒答"这条路径。

    真路径在 answer 层不可达：v0.1 的编译器只能表达"说话人自己的陈述"，
    问不出"另一个主体知不知道"（记为 N6-K1）。所以这里直接喂一个 permission 判定。
    """

    def __init__(self, *a, **k):
        pass

    def decide(self, *a, **k):
        return Decision(Verdict.UNKNOWN, "Occupies(T1, Section_BC, 10.0)",
                        findings=[Finding("permission", "该事实对主体 B 不可见")])


class TestPermissionRefusal:
    def test_permission_never_answered(self, monkeypatch):
        import importlib

        # 注意：包 __init__ 导出了同名函数 `answer`，`import tfm.explain.answer as m`
        # 会拿到函数而不是模块；必须走 importlib 取模块对象。
        mod = importlib.import_module("tfm.explain.answer")

        monkeypatch.setattr(mod, "Gate", _FakeGate)
        kb = n6_scenarios.KB_OCCUPY
        store, rules, onto = n6_scenarios.build(kb)
        got = answer("T1 自 10:00 起占用区段 B—C。", store=store, rules=rules,
                     ontology=onto, agent="B")
        assert got.action == "refuse"
        assert "permission" in got.codes
