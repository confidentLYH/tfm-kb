"""N63（D-78）：「不把下行算进来」和「只说只算上行」是同一件事的两种说法。

N62 只接了肯定式（只算上行）。用户更常说的是「把哪一侧去掉」，于是同一类假违规
换个说法又回来了：库 T1、T2 上行、T3 下行，容量 2，说「不把下行算进来」——
本可以通过，系统仍报超容量。

更糟的一种：`只算上行，不把上行算进来`——两句指向相反，旧实现只听了前半句，
照样给出确定结论，用户无从察觉自己的话被理解成了什么。本文件钉这两件事。
"""

from __future__ import annotations

import pytest

from tfm.explain.answer import answer, direction_filter, direction_filter_detail
from tfm.explain.policy import CODE_POLICY, PRECEDENCE, action_for
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import caveats_of
from tfm.tsrl import parse

DIR3 = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
        'Travels(T3, Section_BC, "down")',
        "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
        "Occupancy(T3, Section_BC, 6, 12)")
GAPMIX = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
          'Travels(T3, Section_BC, "down")',
          "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 20, 30)",
          "Occupancy(T3, Section_BC, 11, 19)")


def _store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ======================================================== A 认话
@pytest.mark.parametrize("text,want,via", [
    ("不把下行算进来", "up", "exclude"),
    ("别把上行算进去", "down", "exclude"),
    ("下行不算", "up", "exclude"),
    ("排除下行", "up", "exclude"),
    ("剔除上行方向的车", "down", "exclude"),
    ("上行车不计", "down", "exclude"),
    ("只算上行", "up", "only"),
    ("只算上行，不把下行算进来", "up", "both"),
    ("只算上行，不把上行算进来", None, "conflict"),
])
def test_exclusion_phrases(text, want, via):
    assert direction_filter_detail(text) == (want, via)


@pytest.mark.parametrize("text", [
    "不按方向计",
    "容量 2，是否超容量？",
    "下行那列车几点到？",     # 只是问到下行，不是把它去掉
])
def test_plain_talk_is_not_a_filter(text):
    assert direction_filter(text) is None
    assert direction_filter_detail(text) == (None, None)


def test_negated_scope_does_not_become_exclusion():
    """「不按方向」是合并口径，不是「去掉某个方向」——两者差一整条结论。"""
    a = answer("BC 区段容量 2，不按方向计，是否超容量？", store=_store(*DIR3))
    assert a.verdict == "CONFLICT"          # 合并峰值 3 > 2
    assert "direction_filter" not in (a.detail.get("proof") or {})


# ======================================================== B 结论
def test_exclusion_changes_verdict():
    a = answer("BC 区段容量 2，不把下行算进来，是否超容量？", store=_store(*DIR3))
    assert a.verdict == "ENTAILED"
    assert a.detail["proof"]["peak"] == 2
    assert a.detail["proof"]["direction_filter_via"] == "exclude"
    assert a.detail["proof"]["excluded_trains"] == ["T3"]


def test_exclusion_is_not_lenient():
    a = answer("BC 区段容量 1，下行不算，是否超容量？", store=_store(*DIR3))
    assert a.verdict == "CONFLICT"


def test_exclusion_on_gap_path():
    a = answer("BC 区段最小间隔 3，排除下行，是否均满足？", store=_store(*GAPMIX))
    assert a.verdict == "ENTAILED"
    b = answer("BC 区段最小间隔 3，是否均满足？", store=_store(*GAPMIX))
    assert b.verdict == "REFUTED"


def test_both_ways_agree():
    a = answer("BC 区段容量 2，只算上行，不把下行算进来，是否超容量？", store=_store(*DIR3))
    assert a.verdict == "ENTAILED"
    assert a.detail["proof"]["direction_filter_via"] == "both"


# ======================================================== C 两句相反
def test_opposite_statements_ask_instead_of_answering():
    a = answer("BC 区段容量 2，只算上行，不把上行算进来，是否超容量？", store=_store(*DIR3))
    assert a.action == "clarify"
    assert a.codes == ("direction_filter_conflict",)
    assert a.detail["missing"][0]["slot"] == "direction_filter"
    assert CODE_POLICY["direction_filter_conflict"][0] == "clarify"
    assert action_for(["direction_filter_conflict"]) == "clarify"
    assert "direction_filter_conflict" in PRECEDENCE


def test_conflict_beats_empty_and_scope():
    """矛盾优先于「空集」与口径：先把话问清，再谈怎么算。"""
    assert PRECEDENCE.index("direction_filter_conflict") < PRECEDENCE.index("direction_filter_empty")
    assert PRECEDENCE.index("direction_filter_conflict") < PRECEDENCE.index("direction_scope_conflict")


# ======================================================== D 证据
def test_caveat_speaks_in_the_users_terms():
    a = answer("BC 区段容量 2，不把下行算进来，是否超容量？", store=_store(*DIR3))
    text = "".join(caveats_of(a))
    assert "下行不算" in text and "T3" in text


def test_note_does_not_rewrite_exclusion_as_only():
    a = answer("BC 区段容量 2，不把下行算进来，是否超容量？", store=_store(*DIR3))
    note = a.detail.get("note") or ""
    assert "下行不算" in note


def test_store_untouched():
    store = _store(*DIR3)
    answer("BC 区段容量 1，不把下行算进来，是否超容量？", store=store)
    assert len(store.facts()) == len(DIR3)


# ======================================================== E 题库与拆分
def test_bench_has_negative_filter_cases():
    from tfm.bench import verifiable as vf
    by_id = {c["id"]: c for c in vf.CASES}
    for cid in ("dir-flt-05", "dir-flt-06", "dir-flt-07", "dir-flt-08"):
        assert cid in by_id
    assert by_id["dir-flt-08"]["expect"] is None


def test_direction_family_lives_in_its_own_module():
    """17 道方向题搬出 verifiable.py：那个文件已经顶到 800 行护栏。"""
    from tfm.bench.cases_direction import DIR_CASES
    from tfm.bench.verifiable import CASES
    assert len(DIR_CASES) >= 21
    assert {c["id"] for c in DIR_CASES} <= {c["id"] for c in CASES}


def test_bench_counts_after_n63():
    from tfm.bench import verifiable as vf
    m = vf.run()["metrics"]
    assert m["n_total"] >= 111
    assert m["n_answerable"] >= 78 and m["n_unanswerable"] >= 33
    assert m["n_suppliable"] == 11
    assert m["judge_accuracy"] == 1.0 and m["hallucination_rate"] == 0.0
