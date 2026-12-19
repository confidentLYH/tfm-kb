"""N61（D-76）：连补两次，第一次的补丁不能丢。

N59 让方向能补，N60 让口径的否定能听懂。把「两列车都缺方向」照着用户会走的路径走一遍，
得到一个死循环：补 T2 → 还缺 T3；补 T3 → **又缺 T2**，永远收敛不了。
根因是 `_supply_fact` 每一次都 `self.store.snapshot()` 重开一张快照，补丁只活在那一次调用里。

本文件钉四件事：
1. 会话持有叠加快照，补丁累积；两车各补一次后能判出结论，且原库一条没动；
2. `supplied_facts` 报全量，顺序就是补入顺序；
3. 两层否定（「不能不按方向」）不猜：报 `ambiguous`，给同一个 `direction_scope` 槽位，答完能收敛；
4. 口径留痕不再只管容量题——间隔题说了「不按方向」也要说一句。
"""

from __future__ import annotations

import pytest

from tfm.explain.answer import direction_scope
from tfm.explain.policy import CODE_POLICY, PRECEDENCE, action_for
from tfm.knowledge.facts import Fact, FactStore
from tfm.llm.contract import ask_json, caveats_of
from tfm.llm.dialog import ClarifySession
from tfm.tsrl import parse

BC = "Section_BC"
#: T1、T2 上行，T3 下行；合并峰值 3（[6,10)），按方向上行 2 / 下行 1。
DIR3 = ('Travels(T1, Section_BC, "up")', 'Travels(T2, Section_BC, "up")',
        'Travels(T3, Section_BC, "down")',
        "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
        "Occupancy(T3, Section_BC, 6, 12)")
#: 只有 T1 有方向，T2、T3 都缺——两轮才能补完。
MISSING2 = ('Travels(T1, Section_BC, "up")',
            "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
            "Occupancy(T3, Section_BC, 6, 12)")
Q_DIR = "BC 区段容量 2，按方向计，是否超容量？"
Q_DOUBLE = "BC 区段容量 2，不能不按方向，是否超容量？"


def _store(*items) -> FactStore:
    s = FactStore()
    for t in items:
        s.add(Fact.from_ast(parse(f"fact {t};")[0].atom))
    return s


# ======================================================== A 会话叠加层
def test_two_missing_trains_are_both_asked():
    payload = ClarifySession(Q_DIR, store=_store(*MISSING2)).ask()
    assert payload["action"] == "clarify"
    assert [s.get("train") for s in payload["clarify"]] == ["T2", "T3"]


def test_first_supply_leaves_only_second_missing():
    s = ClarifySession(Q_DIR, store=_store(*MISSING2))
    s.ask()
    payload = s.supply("上行")
    assert payload["action"] == "clarify"
    assert [x.get("train") for x in payload["clarify"]] == ["T3"]


def test_second_supply_keeps_the_first_patch():
    """本文件的核心：补第二格之后，第一格的补丁还在（以前会又缺 T2，死循环）。"""
    s = ClarifySession(Q_DIR, store=_store(*MISSING2))
    s.ask()
    s.supply("上行")
    payload = s.supply("下行")
    assert payload["action"] == "explain", payload["clarify"]
    assert payload["verdict"] == "ENTAILED"     # 按方向峰值 2 = 容量 2
    assert payload["clarify"] in (None, [])


def test_supplied_facts_accumulate_in_order():
    s = ClarifySession(Q_DIR, store=_store(*MISSING2))
    s.ask()
    assert s.supply("上行")["supplied_facts"] == [
        'Travels(T2, Section_BC, "up")']
    payload = s.supply("下行")
    assert payload["supplied_facts"] == [
        'Travels(T2, Section_BC, "up")', 'Travels(T3, Section_BC, "down")']


def test_base_store_is_not_written():
    store = _store(*MISSING2)
    s = ClarifySession(Q_DIR, store=store)
    s.ask()
    s.supply("上行")
    s.supply("下行")
    assert len(store.facts()) == len(MISSING2)
    assert not any("T2" in k or "T3" in k for k in store.keys())


def test_overlay_is_used_for_recheck():
    s = ClarifySession(Q_DIR, store=_store(*MISSING2))
    s.ask()
    s.supply("上行")
    assert s._store_now() is not None
    assert len(s._store_now().facts()) == len(MISSING2) + 1


def test_turns_record_both_supplies():
    """回放要看得见两格都补过——只留最后一轮等于把过程丢了。"""
    s = ClarifySession(Q_DIR, store=_store(*MISSING2))
    s.ask()
    s.supply("上行")
    payload = s.supply("下行")
    facts = [t.get("fact") for t in payload["turns"] if t["role"] == "supply"]
    assert facts == ['Travels(T2, Section_BC, "up")', 'Travels(T3, Section_BC, "down")']


# ======================================================== B 两层否定
def test_double_negation_is_ambiguous():
    assert direction_scope("BC 区段容量 2，不能不按方向，是否超容量？") == "ambiguous"
    assert direction_scope("BC 区段容量 2，不能不按方向计，是否超容量？") == "ambiguous"


def test_single_negation_is_unchanged():
    assert direction_scope("BC 区段容量 2，不按方向计，是否超容量？") == "merged_explicit"
    assert direction_scope("BC 区段容量 2，按方向计，是否超容量？") == "per_direction"


def test_ambiguous_beats_conflict():
    """两层否定与「又要又不要」同时在场时先问——它更接近「读不准」，不该被读成矛盾。"""
    assert direction_scope("BC 区段容量 2，不能不按方向，也按方向计，是否超容量？") == "ambiguous"


def test_ambiguous_is_clarify_with_slot():
    payload = ask_json(Q_DOUBLE, store=_store(*DIR3))
    assert payload["action"] == "clarify"
    assert "direction_scope_ambiguous" in payload["codes"]
    assert [s["slot"] for s in payload["clarify"]] == ["direction_scope"]


def test_policy_registered_as_clarify():
    assert CODE_POLICY["direction_scope_ambiguous"][0] == "clarify"
    assert action_for(["direction_scope_ambiguous"]) == "clarify"
    assert "direction_scope_ambiguous" in PRECEDENCE
    assert PRECEDENCE.index("direction_scope_ambiguous") < PRECEDENCE.index(
        "direction_scope_conflict")
    # 三元素：动作 / 理由 / 建议动作——澄清必须告诉用户下一步能做什么
    assert len(CODE_POLICY["direction_scope_ambiguous"]) == 3


@pytest.mark.parametrize("answer,verdict", [("按方向", "ENTAILED"), ("不按方向", "CONFLICT")])
def test_supplied_scope_converges(answer, verdict):
    s = ClarifySession(Q_DOUBLE, store=_store(*DIR3))
    s.ask()
    payload = s.supply(answer)
    assert payload["action"] == "explain"
    assert payload["verdict"] == verdict


# ======================================================== C 间隔留痕
def test_merged_scope_caveat_on_gap_path():
    from tfm.explain.answer import answer
    res = answer("BC 区段最小间隔 3 分钟，不按方向计，是否均满足？", store=_store(*DIR3))
    text = "".join(caveats_of(res))
    assert "题面明说不按方向" in text


def test_merged_scope_caveat_appears_once_on_capacity():
    from tfm.explain.answer import answer
    res = answer("BC 区段容量 2，不按方向计，是否超容量？", store=_store(*DIR3))
    text = "".join(caveats_of(res))
    assert text.count("题面明说不按方向") == 1


# ======================================================== D 题库
def test_bench_has_double_negation_case():
    from tfm.bench import verifiable as vf
    by_id = {c["id"]: c for c in vf.CASES}
    assert "dir-neg-05" in by_id
    case = by_id["dir-neg-05"]
    assert case["expect"] is None
    assert case["supply"]["value"] == "按方向"
    assert case["supply"]["expect_after"] == "ENTAILED"


def test_bench_counts_after_n61():
    from tfm.bench import verifiable as vf
    m = vf.run()["metrics"]
    assert m["n_total"] >= 111   # N66 起题库继续增长，这里只守下界
    assert m["n_answerable"] >= 78 and m["n_unanswerable"] >= 33
    assert m["n_suppliable"] == 11
    assert m["judge_accuracy"] == 1.0
    assert m["refusal_accuracy"] == 1.0
    assert m["hallucination_rate"] == 0.0
    assert m["resolved_after_supply_rate"] == 1.0


# ======================================================== E 回归
def test_single_supply_reports_one_fact():
    """只有一格时 `supplied_facts` 仍是一条——累积不能变成「把历史都倒出来」。"""
    only_t2_missing = ('Travels(T1, Section_BC, "up")', 'Travels(T3, Section_BC, "down")',
                       "Occupancy(T1, Section_BC, 0, 10)", "Occupancy(T2, Section_BC, 5, 15)",
                       "Occupancy(T3, Section_BC, 6, 12)")
    s = ClarifySession(Q_DIR, store=_store(*only_t2_missing))
    s.ask()
    assert s.supply("上行")["supplied_facts"] == ['Travels(T2, Section_BC, "up")']
