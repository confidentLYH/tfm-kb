"""N70 / D-85：缺占用窗的那一格，现在真的能补了。

之前 `occupancy` 属 `NEEDS_LIBRARY`，用户答什么都停在 `clarify` 且不吭声。
这轮给它开了一条补事实通道：认 `T5 占用 [8,9)`，写进会话叠加层，再重判。
"""

from __future__ import annotations

import pytest

from tfm.bench.verifiable import _facts
from tfm.explain.answer import answer
from tfm.llm.dialog import can_supply, converse

BASE = _facts((
    'Travels(T3, Section_BC, "down")',
    "Occupancy(T3, Section_BC, 6, 12)",
))
# T5 已有方向（down）但没窗 —— 用来测方向冲突
WITH_T5_DIR = _facts((
    'Travels(T3, Section_BC, "down")',
    'Travels(T5, Section_BC, "down")',
    "Occupancy(T3, Section_BC, 6, 12)",
))
Q_UP = "BC 区段容量 2，只算上行，是否超容量？"


def _rejects(payload):
    return [t for t in payload.get("turns") or [] if t.get("role") == "reject"]


# ---------------------------------------------------------------- 通道开关
def test_occupancy_can_be_supplied():
    assert can_supply("occupancy") is True


@pytest.mark.parametrize("name", ["occupancy_end", "occupancy_fix"])
def test_other_library_slots_still_refuse(name):
    assert can_supply(name) is False


# ---------------------------------------------------------------- 合法补窗
def test_supply_one_window_changes_verdict():
    p = converse(Q_UP, {"occupancy": "T5 占用 [8,9)"}, store=BASE)
    assert "Occupancy(T5, Section_BC, 8, 9)" in (p.get("supplied_facts") or [])
    # 补一条后不再「一列都不剩」，而是「只剩一列」→ unbound
    assert p["codes"] == ["unbound"], p["codes"]


def test_supply_accepts_without_the_word_zhanyong():
    p = converse(Q_UP, {"occupancy": "T5 [8,9)"}, store=BASE)
    assert "Occupancy(T5, Section_BC, 8, 9)" in (p.get("supplied_facts") or [])


def test_supply_records_direction_from_question():
    """题面说「只算上行」，补进来的窗就按上行记——否则下一轮又被问方向。"""
    p = converse(Q_UP, {"occupancy": "T5 占用 [8,9)"}, store=BASE)
    facts = p.get("supplied_facts") or []
    assert 'Travels(T5, Section_BC, "up")' in facts


def test_supply_two_windows_reaches_verdict():
    p = converse(Q_UP, {"occupancy": ["T5 占用 [8,9)", "T6 占用 [8.5,9.5)"]}, store=BASE)
    assert p["action"] == "explain"
    assert p["verdict"] == "ENTAILED"


def test_supply_two_windows_conflict_when_capacity_one():
    p = converse("BC 区段容量 1，只算上行，是否超容量？",
                 {"occupancy": ["T5 占用 [8,9)", "T6 占用 [8.5,9.5)"]}, store=BASE)
    assert p["verdict"] == "CONFLICT"


# ---------------------------------------------------------------- 拒收情形
def test_reject_without_train():
    p = converse(Q_UP, {"occupancy": "[8,9)"}, store=BASE)
    assert [t["reason"] for t in _rejects(p)] == ["no_window"]


def test_reject_closed_interval():
    """`[8,9]` 含 9 点，`[8,9)` 不含——差一个点就可能改结论，所以拒收不猜。"""
    p = converse(Q_UP, {"occupancy": "T5 占用 [8,9]"}, store=BASE)
    assert [t["reason"] for t in _rejects(p)] == ["no_window"]


def test_reject_reversed_interval():
    p = converse(Q_UP, {"occupancy": "T5 占用 [9,8)"}, store=BASE)
    assert [t["reason"] for t in _rejects(p)] == ["bad_window"]


def test_reject_existing_window():
    p = converse(Q_UP, {"occupancy": "T3 占用 [1,2)"}, store=BASE)
    assert [t["reason"] for t in _rejects(p)] == ["occupancy_conflict"]


def test_reject_non_numeric():
    p = converse(Q_UP, {"occupancy": "T5 占用 [a,b)"}, store=BASE)
    assert [t["reason"] for t in _rejects(p)] == ["no_window"]


def test_reject_direction_conflict():
    """库里写着 T5 是下行，题面要上行——不覆盖。"""
    p = converse(Q_UP, {"occupancy": "T5 占用 [8,9)"}, store=WITH_T5_DIR)
    assert [t["reason"] for t in _rejects(p)] == ["direction_conflict"]


# ---------------------------------------------------------------- 不污染原库
def test_original_store_untouched():
    converse(Q_UP, {"occupancy": ["T5 占用 [8,9)", "T6 占用 [8.5,9.5)"]}, store=BASE)
    r = answer(Q_UP, store=BASE)
    assert r.codes == ("direction_filter_empty",)


# ---------------------------------------------------------------- 说清只在会话里
def test_caveat_says_session_only():
    p = converse(Q_UP, {"occupancy": "T5 占用 [8,9)"}, store=BASE)
    text = " ".join(p.get("caveats") or [])
    assert "只活在本次会话" in text


# ---------------------------------------------------------------- 追问带方向
def test_slot_carries_want():
    r = answer(Q_UP, store=BASE)
    slot = r.detail["missing"][0]
    assert slot["slot"] == "occupancy"
    assert slot.get("want") == "up"


def test_ask_tells_how_to_supply():
    r = answer(Q_UP, store=BASE)
    ask = r.detail["missing"][0]["ask"]
    assert "写成「T5 占用 [8,9)」就能补" in ask
