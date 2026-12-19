"""N64（D-79）：把 N63 的三条排除式扩到「先不管 / 放一边 / 忽略」，并给读不准的留出口。

N63 只接了「算 / 考虑」这一族。用户说「下行先不管」「把下行放一边」「忽略下行」时，
三条正则一个字都不命中，系统悄悄退回合并，又把三车重叠的峰值 3 判成超容量——
同一类假违规换第三个说法回来。本文件钉三件事：

1. 这些说法要认出方向（R1）；
2. 「不管怎样」是连词，不许当成排除（R2）——它和 `不管下行` 只差两个字；
3. 说了「先不管」却说不出哪一侧时，要问一句，不许沉默退回合并（R3）。
"""

from __future__ import annotations

import pytest

from tfm.explain.answer import answer, direction_filter_detail, filter_unclear
from tfm.explain.policy import CODE_POLICY, PRECEDENCE, action_for
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.dialog import NEEDS_CHOICE, ClarifySession, SupplyRejected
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


# ======================================================== A 认话（R1）
@pytest.mark.parametrize("text,want", [
    ("下行先不管", "up"),
    ("把下行放一边", "up"),
    ("下行先不看", "up"),
    ("忽略下行", "up"),
    ("下行别管了", "up"),
    ("不管下行", "up"),
    ("把上行搁置", "down"),
    ("下行不管了", "up"),
    ("上行车不算", "down"),
])
def test_new_exclusion_phrases(text, want):
    got, via = direction_filter_detail(text)
    assert got == want
    assert via == "exclude"


# ======================================================== B 连词不误伤（R2）
@pytest.mark.parametrize("text", [
    "不管下行怎样，容量都是 2",
    "不管下行如何",
    "不管上行是否准点",
])
def test_conjunction_bu_guan_is_not_exclusion(text):
    """「不管怎样」与「不管下行」只差两个字，误判就是结论相反。"""
    assert direction_filter_detail(text) == (None, None)


# ======================================================== C 结论
def test_xian_bu_guan_changes_verdict():
    a = answer("BC 区段容量 2，下行先不管，是否超容量？", store=_store(*DIR3))
    assert a.verdict == "ENTAILED"
    assert a.detail["proof"]["peak"] == 2
    assert a.detail["proof"]["direction_filter_via"] == "exclude"
    assert a.detail["proof"]["excluded_trains"] == ["T3"]


def test_fang_yi_bian_is_not_lenient():
    a = answer("BC 区段容量 1，把下行放一边，是否超容量？", store=_store(*DIR3))
    assert a.verdict == "CONFLICT"


def test_hu_lue_on_gap_path():
    a = answer("BC 区段最小间隔 3，忽略下行，是否均满足？", store=_store(*GAPMIX))
    assert a.verdict == "ENTAILED"
    b = answer("BC 区段最小间隔 3，是否均满足？", store=_store(*GAPMIX))
    assert b.verdict == "REFUTED"


# ======================================================== D 读不准就问（R3）
def test_unclear_asks_instead_of_merging():
    a = answer("先不管那些车，BC 区段上行这边容量 2，是否超容量？", store=_store(*DIR3))
    assert a.action == "clarify"
    assert a.codes == ("direction_filter_unclear",)
    assert a.detail["missing"][0]["slot"] == "direction_filter"
    assert a.detail["proof"]["direction_filter_unclear"] is True
    assert a.detail["proof"]["direction_filter_hint"] == "先不管"


def test_unclear_does_not_guess_a_side():
    """读不准时不许给结论——哪怕合并口径「也能算」。"""
    a = answer("先不管那些车，BC 区段上行这边容量 2，是否超容量？", store=_store(*DIR3))
    assert a.verdict == "NOT_APPLICABLE"
    assert "peak" not in (a.detail.get("proof") or {})


def test_unclear_slot_is_askable_but_not_fillable():
    """同 N63 的 conflict 一格：能问、答了不受理（本层不改写用户的题面）。"""
    assert "direction_filter" in NEEDS_CHOICE
    sess = ClarifySession("先不管那些车，BC 区段上行这边容量 2，是否超容量？",
                          store=_store(*DIR3))
    sess.ask()
    with pytest.raises(SupplyRejected) as exc:
        sess.supply("只算上行")
    assert exc.value.reason == "needs_choice"


def test_unclear_code_is_declared():
    assert CODE_POLICY["direction_filter_unclear"][0] == "clarify"
    assert action_for(["direction_filter_unclear"]) == "clarify"
    assert PRECEDENCE.index("direction_filter_unclear") < PRECEDENCE.index("direction_filter_empty")


def test_conflict_beats_unclear():
    """两句相反比读不准更确定：先问矛盾那一句。"""
    assert PRECEDENCE.index("direction_filter_conflict") < PRECEDENCE.index("direction_filter_unclear")


def test_no_unclear_when_no_direction_word():
    """没有方向词就没有「读不出哪一侧」这回事，退回合并，不打扰用户。"""
    assert filter_unclear("先不管那些车，BC 区段容量 2，是否超容量？") is None


def test_no_unclear_when_filter_is_recognized():
    assert filter_unclear("BC 区段容量 2，下行先不管，是否超容量？") is None


# ======================================================== E 不误伤既有说法
@pytest.mark.parametrize("text,want,via", [
    ("只算上行", "up", "only"),
    ("不把下行算进来", "up", "exclude"),
    ("排除下行", "up", "exclude"),
    ("下行不算", "up", "exclude"),
    ("只算上行，不把上行算进来", None, "conflict"),
    ("不按方向计", None, None),
])
def test_existing_filter_phrases_still_work(text, want, via):
    assert direction_filter_detail(text) == (want, via)


def test_unclear_never_fires_on_existing_bench():
    from tfm.bench import verifiable as vf
    hits = [c["id"] for c in vf.CASES
            if filter_unclear(c.get("question") or "") and c["id"] != "dir-flt-12"]
    assert hits == []


# ======================================================== F 题库
def test_bench_has_n64_cases():
    from tfm.bench import verifiable as vf
    by_id = {c["id"]: c for c in vf.CASES}
    for cid in ("dir-flt-09", "dir-flt-10", "dir-flt-11", "dir-flt-12"):
        assert cid in by_id
    assert by_id["dir-flt-12"]["expect"] is None


def test_bench_counts_after_n64():
    from tfm.bench import verifiable as vf
    m = vf.run()["metrics"]
    assert m["n_total"] >= 111
    assert m["n_answerable"] >= 78 and m["n_unanswerable"] >= 33
    assert m["n_suppliable"] == 11
    assert m["judge_accuracy"] == 1.0 and m["hallucination_rate"] == 0.0


def test_direction_family_grew_to_21():
    from tfm.bench.cases_direction import DIR_CASES
    assert len(DIR_CASES) >= 21
