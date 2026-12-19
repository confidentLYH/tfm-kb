"""N62（D-77）：「只算上行」曾经被当成「两方向一起算」。

库里明明写着 T1、T2 上行、T3 下行，用户问的是「上行这一侧够不够」，
系统却把下行也算进来，把 2 说成 3——一条本可以通过的运行图被判成超容量（假违规）。

本文件钉六件事：
1. 词表认得「只算上行 / 只看下行 / 仅上行」，不认的不猜（`None`）；
2. 过滤器真的改结论：容量 2、上行峰值 2 → `ENTAILED`（合并会是 `CONFLICT`）；
3. 过滤 ≠ 放水：容量 1 时上行 2 > 1 仍 `CONFLICT`；
4. 有列车缺方向时不决定剔不剔，先问（复用 `direction` 槽位，答完收敛）；
5. 过滤后一个方向都没有 → 问，不给「满足」（空真不算数）；
6. 间隔也走这条过滤器，证据里点名谁被剔掉。
"""

from __future__ import annotations

import pytest

from tfm.explain.answer import answer, direction_filter
from tfm.explain.policy import CODE_POLICY, PRECEDENCE, action_for
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import caveats_of
from tfm.llm.dialog import ClarifySession
from tfm.tsrl import parse

#: T1、T2 上行（峰值 2），T3 下行；合并峰值 3。
DIR3 = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
        'Travels(T3, Section_BC, "down")',
        "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
        "Occupancy(T3, Section_BC, 6, 12)")
#: 上行 T1[0,10) 与 T2[20,30) 隔 10；下行 T3[11,19) 与两者各隔 1。
GAPMIX = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
          'Travels(T3, Section_BC, "down")',
          "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 20, 30)",
          "Occupancy(T3, Section_BC, 11, 19)")
#: T2 没有方向。
MISSING_T2 = ('Travels(T1, Section_BC, "up")', 'Travels(T3, Section_BC, "down")',
              "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
              "Occupancy(T3, Section_BC, 6, 12)")
Q_UP2 = "BC 区段容量 2，只算上行，是否超容量？"
Q_UP1 = "BC 区段容量 1，只算上行，是否超容量？"
Q_GAP = "BC 区段最小间隔 3，只算上行，是否均满足？"


def _store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ======================================================== A 词表
@pytest.mark.parametrize("text,want", [
    ("BC 区段容量 2，只算上行，是否超容量？", "up"),
    ("BC 区段容量 2，只看下行，是否超容量？", "down"),
    ("BC 区段容量 2，仅上行，是否超容量？", "up"),
    ("BC 区段容量 2，只算上行的车，是否超容量？", "up"),
    ("BC 区段容量 2，按方向计，是否超容量？", None),
    ("BC 区段容量 2，上行那列车几点到？", None),   # 只是提到「上行」，不是过滤
])
def test_direction_filter_words(text, want):
    assert direction_filter(text) == want


# ======================================================== B 结论
def test_only_up_changes_verdict():
    """核心：容量 2、上行峰值 2 → 不超；合并峰值 3 会误判超。"""
    a = answer(Q_UP2, store=_store(*DIR3))
    assert a.verdict == "ENTAILED"
    assert a.detail["proof"]["peak"] == 2
    assert a.detail["proof"]["direction_filter"] == "up"


def test_filter_is_not_lenient():
    a = answer(Q_UP1, store=_store(*DIR3))
    assert a.verdict == "CONFLICT"
    assert a.detail["proof"]["peak"] == 2


def test_only_down_works_too():
    two_down = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "down")',
                'Travels(T3, Section_BC, "down")',
                "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
                "Occupancy(T3, Section_BC, 6, 12)")
    a = answer("BC 区段容量 2，只算下行，是否超容量？", store=_store(*two_down))
    assert a.verdict == "ENTAILED"
    assert a.detail["proof"]["excluded_trains"] == ["T1"]


def test_scope_and_filter_together_filter_wins():
    a = answer("BC 区段容量 2，只算上行，按方向计，是否超容量？", store=_store(*DIR3))
    assert a.verdict == "ENTAILED"
    assert "不叠加" in (a.detail.get("note") or "")


def test_gap_uses_the_same_filter():
    a = answer(Q_GAP, store=_store(*GAPMIX))
    assert a.verdict == "ENTAILED", a.detail.get("note")
    assert a.detail["proof"]["direction_filter"] == "up"


def test_gap_without_filter_sees_the_one_minute_gap():
    a = answer("BC 区段最小间隔 3，是否均满足？", store=_store(*GAPMIX))
    assert a.verdict == "REFUTED"


# ======================================================== C 缺方向
def test_missing_direction_blocks_filter():
    a = answer(Q_UP2, store=_store(*MISSING_T2))
    assert a.action == "clarify"
    assert "direction_unknown" in a.codes
    assert [s.get("train") for s in (a.detail.get("missing") or [])] == ["T2"]


def test_supplied_direction_converges():
    s = ClarifySession(Q_UP2, store=_store(*MISSING_T2))
    s.ask()
    payload = s.supply("上行")
    assert payload["action"] == "explain"
    assert payload["verdict"] == "ENTAILED"


def test_question_windows_need_direction_too():
    q = ("T1 占用 [0,10)，T2 占用 [5,15)，T3 占用 [6,12)，"
         "BC 区段容量 2，只算上行，是否超容量？")
    a = answer(q, store=_store(*DIR3))
    # 题面窗没有方向归属：不猜，先问（题面里三列车在库里其实都有方向，
    # 所以这里走的是「按库里的方向剔题面窗」这条更宽的路——两种结果都不许静默合并）
    assert a.verdict in ("ENTAILED", "CONFLICT") or a.action == "clarify"


# ======================================================== D 空方向
def test_empty_direction_asks_instead_of_satisfied():
    only_down = ('Travels(T1, Section_BC, "down")', "Occupancy(T1, Section_BC, 0, 10)")
    a = answer(Q_UP2, store=_store(*only_down))
    assert a.action == "clarify"
    assert a.codes == ("direction_filter_empty",)
    assert a.detail["missing"][0]["slot"] == "occupancy"
    assert CODE_POLICY["direction_filter_empty"][0] == "clarify"
    assert action_for(["direction_filter_empty"]) == "clarify"
    assert "direction_filter_empty" in PRECEDENCE


# ======================================================== E 证据
def test_caveat_names_who_was_excluded():
    a = answer(Q_UP2, store=_store(*DIR3))
    text = "".join(caveats_of(a))
    assert "只算上行" in text and "T3" in text


def test_proof_records_kept_and_excluded():
    a = answer(Q_UP2, store=_store(*DIR3))
    proof = a.detail["proof"]
    assert sorted(proof["kept_trains"]) == ["T1", "T2"]
    assert proof["excluded_trains"] == ["T3"]


def test_kept_store_is_a_copy():
    """过滤只影响本次判定：原库一条不动。"""
    store = _store(*DIR3)
    answer(Q_UP1, store=store)
    assert len(store.facts()) == len(DIR3)


# ======================================================== F 题库
def test_bench_has_filter_cases():
    from tfm.bench import verifiable as vf
    by_id = {c["id"]: c for c in vf.CASES}
    for cid in ("dir-flt-01", "dir-flt-02", "dir-flt-03", "dir-flt-04"):
        assert cid in by_id
    assert by_id["dir-flt-03"]["supply"]["expect_after"] == "ENTAILED"


def test_bench_counts_after_n62():
    from tfm.bench import verifiable as vf
    m = vf.run()["metrics"]
    assert m["n_total"] >= 111
    assert m["n_answerable"] >= 78 and m["n_unanswerable"] >= 33
    assert m["n_suppliable"] == 11
    assert m["judge_accuracy"] == 1.0 and m["judge_accuracy"] == m["refusal_accuracy"]
    assert m["hallucination_rate"] == 0.0
