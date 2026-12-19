"""N60（D-75）：「不按方向」曾经被读成「按方向」。

N57 的口径识别只问「有没有出现口径词」，不问前面有没有「不」。于是
「不按方向计」命中「按方向」，系统把合并峰值 3 算成按方向峰值 2，
一条**超容量**被答成「不超」——该报的没报，而且不报错、不拒判，看不出异常。

本文件钉七件事：
1. 四值口径（`default` / `per_direction` / `merged_explicit` / `conflict`）都认得；
2. 否定式真的改结论：同一组数据，按方向 `ENTAILED`、不按方向 `CONFLICT`；
3. 听懂否定 ≠ 否定就判违规：容量 3 时合并峰值 3 仍 `ENTAILED`；
4. 说了「不按方向」要留痕：`proof` / `note` / `caveats` 三处都能看见；
5. 两种口径并存的句子不替用户选，而是问一句，且**问得出可答的槽位**；
6. 答了之后题面被改写（不是叠加），能收敛；
7. 题面自带窗时，否定式不需要每段方向。
"""

from __future__ import annotations

import importlib

import pytest

from tfm.explain.answer import direction_scope, strip_scope
from tfm.explain.policy import CODE_POLICY, PRECEDENCE, action_for
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.dialog import SUPPLIABLE, SUPPLY_REJECTS, ClarifySession, SupplyRejected
from tfm.tsrl import parse

BC = "Section_BC"
#: T1、T2 上行，T3 下行；合并峰值 3（[6,10)），按方向上行 2 / 下行 1。
DIR3 = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
        'Travels(T3, Section_BC, "down")',
        "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
        "Occupancy(T3, Section_BC, 6, 12)")
QUESTION_BOTH = "BC 区段容量 2，按方向计，不按方向计，是否超容量？"


def _store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def _answer(text, *facts):
    mod = importlib.import_module("tfm.explain.answer")
    return mod.answer(text, store=_store(*(facts or DIR3)))


# ------------------------------------------------------------ 1. 四值
class TestFourValues:
    @pytest.mark.parametrize("text,expect", [
        ("BC 区段容量 2，按方向计，是否超容量？", "per_direction"),
        ("BC 区段容量 2，分方向看，是否超容量？", "per_direction"),
        ("BC 区段容量 2，区分上下行，是否超容量？", "per_direction"),
        ("BC 区段容量 2，上下行分别计，是否超容量？", "per_direction"),
        ("BC 区段容量 2，不按方向计，是否超容量？", "merged_explicit"),
        ("BC 区段容量 2，不分方向，是否超容量？", "merged_explicit"),
        ("BC 区段容量 2，无需按方向，是否超容量？", "merged_explicit"),
        ("BC 区段容量 2，不用按方向计，是否超容量？", "merged_explicit"),
        ("BC 区段容量 2，不区分方向，是否超容量？", "merged_explicit"),
        ("BC 区段容量 2，不要再按方向算了，是否超容量？", "merged_explicit"),
        ("BC 区段容量 2，是否超容量？", "default"),
        ("BC 区段容量 2，上下行都有车，是否超容量？", "default"),  # 描述列车，不是口径
    ])
    def test_scope(self, text, expect):
        assert direction_scope(text) == expect

    def test_conflict(self):
        assert direction_scope(QUESTION_BOTH) == "conflict"


# ------------------------------------------------------------ 2. 结论真的翻过来
class TestVerdictFlips:
    def test_merged_conflicts_where_per_direction_does_not(self):
        """同一组数据、同一容量：按方向不超，不按方向超。"""
        per = _answer("BC 区段容量 2，按方向计，是否超容量？")
        merged = _answer("BC 区段容量 2，不按方向计，是否超容量？")
        assert per.verdict == "ENTAILED" and per.detail["proof"]["peak"] == 2
        assert merged.verdict == "CONFLICT" and merged.detail["proof"]["peak"] == 3

    def test_negation_is_not_always_violation(self):
        """听懂否定 ≠ 「否定就判违规」：容量 3 时合并不超。"""
        a = _answer("BC 区段容量 3，不按方向计，是否超容量？")
        assert a.verdict == "ENTAILED"
        assert a.detail["proof"]["peak"] == 3

    def test_negated_with_question_windows(self):
        """题面自带窗 + 不按方向：不需要每段方向，直接按三段算。"""
        q = ("T1 占用 [0,10)，T2 占用 [5,15)，T3 占用 [6,12)，"
             "BC 区段容量 2，不按方向计，是否超容量？")
        a = _answer(q)
        assert a.verdict == "CONFLICT"
        assert a.detail["proof"]["occupancy_source"] == "question"


# ------------------------------------------------------------ 3. 留痕
class TestEvidence:
    def test_proof_records_scope(self):
        a = _answer("BC 区段容量 2，不按方向计，是否超容量？")
        assert a.detail["proof"]["direction_scope"] == "merged_explicit"

    def test_note_says_merged(self):
        a = _answer("BC 区段容量 2，不按方向计，是否超容量？")
        assert "不按方向" in a.detail.get("note", "") or "不按方向" in str(a.detail)

    def test_default_has_no_such_mark(self):
        """没提口径时不写这条——不替默认口径邀功。"""
        a = _answer("BC 区段容量 2，是否超容量？")
        assert "direction_scope" not in a.detail["proof"]

    def test_caveat_present(self):
        mod = importlib.import_module("tfm.llm.contract")
        a = _answer("BC 区段容量 2，不按方向计，是否超容量？")
        assert any("不按方向" in c for c in mod.caveats_of(a))


# ------------------------------------------------------------ 4. 自相矛盾：问，不猜
class TestConflict:
    def test_action_is_clarify(self):
        a = _answer(QUESTION_BOTH)
        assert a.action == "clarify"
        assert "direction_scope_conflict" in a.codes

    def test_slot_is_answerable(self):
        """拒判必须给出能回答的一格（N38 的规矩）——槽位在 clarify 载荷里，不在 Answer.slots。"""
        mod = importlib.import_module("tfm.llm.contract")
        a = _answer(QUESTION_BOTH)
        payload = mod.ask_json(QUESTION_BOTH, store=_store(*DIR3))
        assert payload["action"] == "clarify"
        slots = payload.get("clarify") or []
        assert slots and slots[0]["slot"] == "direction_scope"
        assert slots[0]["ask"].strip()
        assert "按方向" in slots[0]["ask"]

    def test_policy_says_clarify(self):
        assert CODE_POLICY["direction_scope_conflict"][0] == "clarify"
        assert "direction_scope_conflict" in PRECEDENCE
        assert action_for(["direction_scope_conflict"]) == "clarify"

    def test_policy_has_suggestion(self):
        assert len(CODE_POLICY["direction_scope_conflict"]) == 3


# ------------------------------------------------------------ 5. 答了之后改写题面
class TestSupplyScope:
    def test_supply_merged_converges(self):
        s = ClarifySession(QUESTION_BOTH, store=_store(*DIR3))
        assert s.ask()["action"] == "clarify"
        out = s.supply("不按方向")
        assert out["verdict"] == "CONFLICT"
        assert s.question.count("按方向计") == 1          # 只剩用户选的那一句
        assert not s.question.startswith("BC 区段容量 2，按方向计")

    def test_supply_per_direction_converges(self):
        s = ClarifySession(QUESTION_BOTH, store=_store(*DIR3))
        s.ask()
        out = s.supply("按方向")
        assert out["verdict"] == "ENTAILED"
        assert s.question.count("按方向计") == 1 and "不按方向" not in s.question

    def test_only_one_scope_left_in_question(self):
        s = ClarifySession(QUESTION_BOTH, store=_store(*DIR3))
        s.ask()
        s.supply("合并算")
        assert direction_scope(s.question) == "merged_explicit"

    def test_rejects_unrecognised_scope(self):
        s = ClarifySession(QUESTION_BOTH, store=_store(*DIR3))
        s.ask()
        with pytest.raises(SupplyRejected) as ei:
            s.supply("看情况")
        assert ei.value.reason == "no_scope_word"
        assert s.turns[-1]["role"] == "reject"

    def test_closed_sets(self):
        assert "direction_scope" in SUPPLIABLE
        assert "no_scope_word" in SUPPLY_REJECTS


# ------------------------------------------------------------ 6. strip_scope
class TestStrip:
    def test_strips_all_scope_mentions(self):
        got = strip_scope(QUESTION_BOTH)
        assert "按方向" not in got and "不按方向" not in got
        assert "容量 2" in got and "是否超容量" in got

    def test_keeps_direction_mentions_about_trains(self):
        got = strip_scope("T1 上行、T2 下行，容量 2，是否超容量？")
        assert "上行" in got and "下行" in got


# ------------------------------------------------------------ 7. 题库
class TestBench:
    def test_four_new_cases(self):
        bench = importlib.import_module("tfm.bench.verifiable")
        rows = {r["id"]: r for r in bench.run()["rows"]}
        assert rows["dir-neg-01"]["verdict"] == "CONFLICT"
        assert rows["dir-neg-02"]["verdict"] == "ENTAILED"
        assert rows["dir-neg-03"]["action"] == "clarify"
        assert rows["dir-neg-03"]["resolved"] is True
        assert rows["dir-neg-04"]["verdict"] == "CONFLICT"
        assert len(bench.CASES) >= 111

    def test_metrics_hold(self):
        bench = importlib.import_module("tfm.bench.verifiable")
        m = bench.run()["metrics"]
        assert m["n_answerable"] >= 78 and m["n_unanswerable"] >= 33
        assert m["n_suppliable"] == 11
        assert m["judge_accuracy"] == 1.0 and m["refusal_accuracy"] == 1.0
        assert m["clarify_actionable_rate"] == 1.0
        assert m["resolved_after_supply_rate"] == 1.0
