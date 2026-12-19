"""N38（D-47 / D-48）：澄清要说清缺哪一格，且补上之后要能收敛。

两组验收：
- 单轮：`clarify` 必须点名对象与槽位名，不能只给通用清单；
- 多轮：把答案补回去要真的改变结论，且注入句不能把时刻口径这类语义弄丢。
"""

from __future__ import annotations

import pytest

from tfm.bench.verifiable import TWO, _facts
from tfm.llm.contract import ask_json
from tfm.llm.dialog import (NEEDS_CALIBER, NEEDS_CHOICE, NEEDS_LIBRARY,
                            SUPPLIABLE, SUPPLIABLE_FACT, ClarifySession,
                            can_supply, converse)


def _session(q: str) -> ClarifySession:
    return ClarifySession(q, store=_facts(TWO))


# ---------------------------------------------------------------- 单轮：可回答

def test_clarify_names_the_slot_and_the_target():
    d = ask_json("BC 区段容量上限若干，是否超容量？", store=_facts(TWO))
    assert d["action"] == "clarify"
    slots = d["clarify"]
    assert len(slots) == 1
    assert slots[0]["slot"] == "capacity"
    assert slots[0]["target"] == "BC"
    assert "容量" in slots[0]["ask"] and "几列车" in slots[0]["ask"]


def test_clarify_text_is_not_a_generic_checklist():
    """旧版说「容量取值、占用区间（含开闭）或已知区段集合」——三选一，等于没问。"""
    d = ask_json("BC 区段容量上限若干，是否超容量？", store=_facts(TWO))
    assert "或已知区段集合" not in d["answer"]
    assert "1. " in d["answer"]          # 逐条编号


def test_every_unanswerable_case_exposes_slots():
    """60 题里 12 道不可判题，每道都必须能说出缺哪格（空列表就是没做到）。"""
    from tfm.bench.verifiable import CASES
    for c in CASES:
        if c["expect"] is not None:
            continue
        d = ask_json(c["question"], store=_facts(c["facts"]))
        assert d["action"] in ("clarify", "refuse"), c["id"]
        slots = d["clarify"] or []
        assert slots, c["id"]
        assert all(s.get("slot") and s.get("ask") for s in slots), c["id"]


def test_slot_names_come_from_a_closed_set():
    from tfm.bench.verifiable import CASES
    allowed = (set(SUPPLIABLE) | set(NEEDS_LIBRARY) | set(NEEDS_CALIBER)
               | set(SUPPLIABLE_FACT) | set(NEEDS_CHOICE))  # N59（D-74）：补事实类也算合法槽位
    # N63（D-78）：`direction_filter` 是二选一，能问、明确拒收（`needs_choice`）。
    for c in CASES:
        if c["expect"] is not None:
            continue
        d = ask_json(c["question"], store=_facts(c["facts"]))
        for s in d["clarify"] or []:
            assert s["slot"] in allowed, (c["id"], s["slot"])


# ---------------------------------------------------------------- 多轮：收敛

def test_supply_capacity_flips_to_conflict():
    s = _session("BC 区段容量上限若干，是否超容量？")
    assert s.ask()["action"] == "clarify"
    out = s.supply("1")
    assert out["action"] == "explain"
    assert out["verdict"] == "CONFLICT"
    assert len(out["turns"]) == 2
    assert out["turns"][0]["question"] == "BC 区段容量上限若干，是否超容量？"


def test_supply_min_gap_flips_to_refuted():
    s = _session("BC 区段最小间隔是多少，是否满足？")
    s.ask()
    out = s.supply("3")
    assert out["verdict"] == "REFUTED"      # 两段重叠，间隔为负


def test_supply_speed_limit_flips_to_refuted():
    s = _session("T1 速度记为 132 km/h，是否超速？")
    s.ask()
    out = s.supply("120")
    assert out["verdict"] == "REFUTED"


def test_supply_topology_flips_to_entailed():
    s = _session("申报 A—B 区段是否存在？")
    s.ask()
    out = s.supply("A—B、B—C")
    assert out["verdict"] == "ENTAILED"


def test_supply_keeps_time_semantics():
    """注入「BC 区段 容量为 1」而不是「BC 容量为 1」——少两个字就退回峰值口径。"""
    s = _session("BC 区段在 15 时容量上限若干，是否超容量？")
    s.ask()
    out = s.supply("1")
    assert out["verdict"] == "CONFLICT"
    assert "check:source=kb" in out["trace"]        # 走了知识库
    assert any("as_of=15" in t for t in out["trace"])  # 时刻没丢
    assert "区段" in out["turns"][-1]["injected"]


ONE = ("Occupancy(T1, Section_BC, 10, 20)",)


def test_library_slots_are_refused_not_faked():
    """N46（D-59）改写了这一条：库里只有一条窗时，问的不再是「补一条库记录」。

    旧版问 `occupancy`（要改事实库，本层不代劳）。现在问「还有没有别的车」——
    这句话能答，答了也不动数据源。两件事一起钉：能答的那格可以补，
    **改库的那格仍然不可补**（不假装能替你写数据）。
    """
    s = ClarifySession("BC 区段容量为 1，是否超容量？", store=_facts(ONE))
    d = s.ask()
    assert d["action"] == "clarify"
    assert s.slots[0]["slot"] == "other_trains"
    assert can_supply(s.slots[0]["slot"]) is True
    for name in NEEDS_LIBRARY:
        assert can_supply(name) is False


def test_library_only_window_with_sole_train_statement_resolves():
    """同一个问题，补一句「只有这一列车」就收敛——而且带边界码。"""
    s = ClarifySession("BC 区段容量为 1，是否超容量？", store=_facts(ONE))
    s.ask()
    p = s.supply("没有")
    assert p["action"] == "explain"
    assert p["verdict"] == "ENTAILED"
    assert "partial_occupancy" in p["codes"]


def test_supply_without_a_number_raises():
    s = _session("BC 区段容量上限若干，是否超容量？")
    s.ask()
    with pytest.raises(ValueError, match="没从"):
        s.supply("大概是两列吧")


def test_supply_before_ask_raises():
    with pytest.raises(ValueError, match="没有待补的槽位"):
        _session("BC 区段容量上限若干，是否超容量？").supply("1")


def test_converse_runs_the_whole_loop():
    out = converse("BC 区段容量上限若干，是否超容量？", {"capacity": "2"},
                   store=_facts(TWO))
    assert out["verdict"] == "ENTAILED"        # 峰值 2 = 容量 2
    assert len(out["turns"]) == 2


def test_converse_stops_when_it_cannot_supply():
    """补不了就停在澄清，不许硬编一个值糊过去。"""
    out = converse("BC 区段容量为 1，是否超容量？", {"occupancy": "x"},
                   store=_facts(ONE))
    assert out["action"] == "clarify"
    assert len(out["turns"]) == 1
