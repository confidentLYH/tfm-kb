"""N58（D-73）：缺方向时，拒判要说清**缺哪一格**。

N57 之后「按方向计」这句话真的生效了，代价是拒判变多：库里某列车没有
`Travels/3` 时，检查层只能拒判。但拒判的正文原来只写「有段方向未知」——
用户看不出是哪一段，也看不出该怎么补。

本文件钉五件事：
1. 缺一格时说得出**是哪列车哪一段**（`missing` 里有 `direction` 槽位）；
2. 这一格现在登记进政策表，动作是 `clarify`（不再掉进兜底的 `refuse`）；
3. 方向写坏了（`"sideways"`）也算缺，而且说清是「写坏了」不是「没写」；
4. 这一格**能问、不能补**——`direction` 不在 `SUPPLIABLE` 里，明确报拒收；
5. 不问方向的老问句一个字都不改（新政策不许外溢）。
"""

from __future__ import annotations

import importlib

import pytest

from tfm.check import check_capacity_kb, check_gap_kb
from tfm.check.core import Interval
from tfm.explain.policy import PRECEDENCE, action_for
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm import ask_json
from tfm.llm.dialog import (NEEDS_LIBRARY, SUPPLIABLE, ClarifySession, SupplyRejected,
                            can_supply)
from tfm.tsrl import parse

BC = "Section_BC"

#: T1 有方向、T2 没有。按方向计必然有一格不知道。
HALF = ('Travels(T1, Section_BC, "up")',
        "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)")

#: 同一条 T2，方向写成不认识的词。
ODD = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "sideways")',
       "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)")


def _store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


def _ask(question: str, *facts) -> dict:
    return ask_json(question, store=_store(*facts))


# ------------------------------------------------------------ 1. 说得清缺哪一格

class TestItNamesTheGap:
    def test_missing_train_is_named(self):
        d = _ask("BC 区段容量 2，按方向计，是否超容量？", *HALF)
        assert d["action"] == "clarify"
        slots = d["clarify"]
        assert [s["slot"] for s in slots] == ["direction"]
        # 点名的必须是缺的那一列车，不能是「有段方向未知」这种含糊话
        assert "T2" in slots[0]["ask"]
        assert "T1" not in slots[0]["ask"]

    def test_note_names_the_train_too(self):
        r = check_capacity_kb(_store(*HALF), section=BC, capacity=2,
                              direction_aware=True)
        assert r.codes == ("direction_unknown",)
        assert "T2 第 1 段" in r.note
        assert "不猜方向" in r.note

    def test_proof_says_which_label_is_missing(self):
        r = check_capacity_kb(_store(*HALF), section=BC, capacity=2,
                              direction_aware=True)
        assert r.proof["missing_direction"] == ["T2#1"]
        assert r.proof["malformed_direction"] == []

    def test_slot_target_is_the_section(self):
        r = check_capacity_kb(_store(*HALF), section=BC, capacity=2,
                              direction_aware=True)
        slot = r.missing[0]
        assert slot["slot"] == "direction"
        assert slot["target"] == BC
        assert "Section_BC" in slot["label"]


# ------------------------------------------------------------ 2. 写坏了 ≠ 没写

class TestMalformedIsItsOwnCode:
    def test_unknown_word_is_malformed_not_missing(self):
        r = check_capacity_kb(_store(*ODD), section=BC, capacity=2,
                              direction_aware=True)
        assert r.codes == ("direction_malformed",)
        assert r.proof["malformed_direction"] == ["T2#1"]
        assert r.proof["missing_direction"] == []

    def test_still_points_at_the_train(self):
        d = _ask("BC 区段容量 2，按方向计，是否超容量？", *ODD)
        assert d["action"] == "clarify"
        assert "T2" in d["clarify"][0]["ask"]


# ------------------------------------------------------------ 3. 政策表登记

class TestPolicyRegistration:
    def test_both_codes_clarify(self):
        assert action_for({"direction_unknown"}) == "clarify"
        assert action_for({"direction_malformed"}) == "clarify"

    def test_comes_after_same_train_overlap(self):
        """同车自重叠更硬——它是「数据本身有问题」，先说它。"""
        order = list(PRECEDENCE)
        assert order.index("same_train_overlap") < order.index("direction_unknown")
        assert order.index("direction_malformed") < order.index("kb_disagrees")

    def test_direction_outranks_kb_disagrees(self):
        assert action_for({"direction_unknown", "kb_disagrees"}) == "clarify"
        assert action_for({"direction_unknown", "vague_threshold"}) == "clarify"


# ------------------------------------------- 4. 能问；N59 起「不能补」已被接走

class TestAskableAndNowSuppliable:
    """N58 时这一节的标题是「能问、不能补」。

    N59（D-74）把它接走了：方向能补，但补的是**事实**（`Travels/3`），不是题面里的一句话。
    所以这里断言的是「交接」这件事本身——旧限制被登记过，也被替换过，不是悄悄改的。
    """

    def test_statement_channel_still_excludes_direction(self):
        """`SUPPLIABLE` 是「追加一句话」的通道，方向仍然进不去。"""
        assert "direction" not in SUPPLIABLE

    def test_it_left_the_library_list(self):
        assert "direction" not in NEEDS_LIBRARY
        assert can_supply("direction") is True

    def test_supplying_it_now_converges(self):
        sess = ClarifySession("BC 区段容量 2，按方向计，是否超容量？", store=_store(*HALF))
        first = sess.ask()
        assert first["action"] == "clarify"
        out = sess.supply("上行")
        assert out["action"] == "explain"
        assert out["verdict"] == "ENTAILED"          # T1、T2 都上行 → 峰值 2 = 容量
        assert out["supplied_facts"] == ['Travels(T2, Section_BC, "up")']

    def test_rejection_is_still_possible_for_bad_words(self):
        """能补 ≠ 什么都收：「T2 是上行」这种整句照旧拒收。"""
        sess = ClarifySession("BC 区段容量 2，按方向计，是否超容量？", store=_store(*HALF))
        sess.ask()
        with pytest.raises(SupplyRejected) as ei:
            sess.supply("T2 是上行")
        assert ei.value.reason == "no_direction_word"
        assert ei.value.slot == "direction"


# ------------------------------------------------------------ 5. 不许外溢

class TestNoSpillOver:
    def test_same_facts_without_scope_word_still_answers(self):
        """不问方向，同一组数据照旧答——缺方向不影响老口径。"""
        d = _ask("BC 区段容量 2，是否超容量？", *HALF)
        assert d["action"] == "explain"
        assert d["verdict"] == "ENTAILED"      # 峰值 2 = 容量
        assert d["clarify"] is None

    def test_gap_path_behaves_the_same(self):
        d = _ask("BC 区段最小间隔 3 分钟，按方向比，是否违反？", *HALF)
        assert d["action"] == "clarify"
        assert d["clarify"][0]["slot"] == "direction"
        r = check_gap_kb(_store(*HALF), section=BC, min_gap=3, direction_aware=True)
        assert r.codes == ("direction_unknown",)
        assert r.proof["missing_direction"] == ["T2#1"]

    def test_question_side_windows_get_one_slot_per_train(self):
        """题面自己给窗时，每一列车都要问一次，不是只问一句。"""
        r = check_capacity_kb(_store(), section=BC, capacity=2, direction_aware=True,
                              windows={
                                  "T1": Interval(0, 10, lc=True, rc=False),
                                  "T2": Interval(5, 15, lc=True, rc=False)})
        assert r.codes == ("direction_unknown",)
        assert [m["slot"] for m in r.missing] == ["direction", "direction"]
        assert "T1" in r.missing[0]["ask"] and "T2" in r.missing[1]["ask"]


# ------------------------------------------------------------ 6. 题库与入口

class TestBenchAndEntry:
    def test_bench_case_is_registered_as_clarify(self):
        bench = importlib.import_module("tfm.bench.verifiable")
        row = next(r for r in bench.run()["rows"] if r["id"] == "dir-cap-03")
        assert row["verdict"] is None
        assert row["action"] == "clarify"
        assert row["slots"] == ["direction"]
        assert row["actionable"] is True

    def test_bench_metrics_hold(self):
        bench = importlib.import_module("tfm.bench.verifiable")
        m = bench.run()["metrics"]
        assert m["n_total"] >= 111       # N60 +4、N61 +1、N62 +4、N63 +4、N64 +4、N66 +4
        assert m["clarify_actionable_rate"] == 1.0
        assert m["refusal_accuracy"] == 1.0
        assert m["hallucination_rate"] == 0.0
