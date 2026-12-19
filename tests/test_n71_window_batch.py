"""N71 / D-86：库空那一格收一批窗，而不是往题面后面粘一句话。

N70 开了 `occupancy`（单条、库里别的车有窗时缺一格）；这一轮开的是**库空**那一格：
`window_fix`。探针实测过三件事，这轮的断言就钉这三件：

1. 补一条窗，系统前进不了（答了等于没答）；
2. 补两条窗"碰巧"通了，但 `supplied_facts` 空、`caveats` 空、判定依据从库偷换成题面；
3. `target` 是区段名时会拼出「BC 区段 占用 [0,5)」这种主体错位的假话。
"""

from __future__ import annotations

import pytest

from tfm.bench.verifiable import _facts
from tfm.check.kb import check_capacity_kb
from tfm.explain.answer import answer
from tfm.llm.dialog import ClarifySession, _section_name, _window_from_library
from tfm.llm.dialog import converse

EMPTY = _facts(('Travels(T1, Section_BC, "up")',))
Q = "BC 区段容量 2，是否超容量？"
Q1 = "BC 区段容量 1，是否超容量？"


def _rejects(payload):
    return [t for t in payload.get("turns") or [] if t.get("role") == "reject"]


def _reasons(payload):
    return [t["reason"] for t in _rejects(payload)]


def _slot():
    return answer(Q, store=EMPTY).detail["missing"][0]


# ---------------------------------------------------------------- 槽位自报来源
def test_kb_empty_slot_marks_library():
    """库空那一格必须自报 `source="library"`，不许补全层靠猜。"""
    r = check_capacity_kb(EMPTY, section="Section_BC", capacity=2)
    assert r.missing[0]["slot"] == "window_fix"
    assert r.missing[0]["source"] == "library"


def test_text_path_window_slot_is_library_by_target():
    """自然语言入口这一格没有 source，但 target 是区段——按「窗在库里」处理。"""
    slot = _slot()
    assert slot["slot"] == "window_fix"
    assert _window_from_library(slot) is True


def test_train_target_stays_text_source():
    """target 是车次（题面那条窗写坏了）时不能当库空处理。"""
    assert _window_from_library({"slot": "window_fix", "target": "T1"}) is False
    assert _window_from_library({"slot": "window_fix", "target": "T1",
                                 "source": "text"}) is False


def test_section_name_handles_both_labels():
    assert _section_name("BC 区段") == "Section_BC"
    assert _section_name("B—C 区段") == "Section_BC"
    assert _section_name("Section_BC") == "Section_BC"


# ---------------------------------------------------------------- 补完之后要前进
def test_one_window_moves_forward():
    """R5：补一条窗不许原地问同一格。"""
    p = converse(Q, {"window_fix": "T1 占用 [0,5)"}, store=EMPTY)
    slots = [t for t in p["turns"] if t.get("clarify")]
    assert slots[-1]["clarify"][0]["slot"] == "other_trains", slots[-1]


def test_one_window_plus_no_others_reaches_verdict():
    s = ClarifySession(Q, store=EMPTY)
    s.ask()
    s.supply("T1 占用 [0,5)")
    p = s.supply("没有")
    assert p["action"] == "explain"
    assert p["verdict"] == "ENTAILED"
    assert "partial_occupancy" in p["codes"]


def test_two_windows_in_one_reply_reaches_verdict():
    p = converse(Q, {"window_fix": "T1 占用 [0,5)，T2 占用 [3,8)"}, store=EMPTY)
    assert p["action"] == "explain"
    assert p["verdict"] == "ENTAILED"


def test_capacity_one_conflicts():
    p = converse(Q1, {"window_fix": "T1 占用 [0,5)，T2 占用 [3,8)"}, store=EMPTY)
    assert p["verdict"] == "CONFLICT"


@pytest.mark.parametrize("text", ["T1 [0,5)，T2 [3,8)", "T1占用[0,5)，T2占用[3,8)",
                                  "T1 占用 [0,5)、T2 占用 [3,8)"])
def test_windows_without_the_word_zhanyong(text):
    """省掉「占用」也是窗；一句话里多条用逗号/顿号隔开都收。"""
    p = converse(Q, {"window_fix": text}, store=EMPTY)
    assert p["action"] == "explain", p["codes"]


# ---------------------------------------------------------------- 不许改题面
def test_question_untouched():
    """R6：库空这一格补的是事实，不许把窗粘进用户的问句。"""
    s = ClarifySession(Q, store=EMPTY)
    s.ask()
    s.supply("T1 占用 [0,5)，T2 占用 [3,8)")
    assert s.question == Q


def test_facts_are_recorded():
    p = converse(Q, {"window_fix": "T1 占用 [0,5)，T2 占用 [3,8)"}, store=EMPTY)
    facts = p.get("supplied_facts") or []
    assert "Occupancy(T1, Section_BC, 0, 5)" in facts
    assert "Occupancy(T2, Section_BC, 3, 8)" in facts


def test_caveats_say_session_only():
    p = converse(Q, {"window_fix": "T1 占用 [0,5)，T2 占用 [3,8)"}, store=EMPTY)
    text = " ".join(p.get("caveats") or [])
    assert "只活在本次会话" in text
    assert "原库一个字节没动" in text


def test_one_window_caveat_promises_more_questions():
    p = converse(Q, {"window_fix": "T1 占用 [0,5)"}, store=EMPTY)
    assert "答完才能判" in " ".join(p.get("caveats") or [])


# ---------------------------------------------------------------- 拒收
def test_reject_no_train():
    """`[0,5)` 没车次——占用的主体是列车，不许拿区段名顶上。"""
    assert _reasons(converse(Q, {"window_fix": "[0,5)"}, store=EMPTY)) == ["no_train"]


def test_reject_closed_interval():
    assert _reasons(converse(Q, {"window_fix": "T1 占用 [0,5]"}, store=EMPTY)) == ["no_window"]


def test_reject_reversed():
    assert _reasons(converse(Q, {"window_fix": "T1 占用 [9,8)"}, store=EMPTY)) == ["bad_window"]


def test_reject_duplicate_train():
    """同一列车报两遍：不知道该用哪条，替人挑一条等于编数据。"""
    p = converse(Q, {"window_fix": "T1 占用 [0,5)，T1 占用 [3,8)"}, store=EMPTY)
    assert _reasons(p) == ["duplicate_train"]


def test_reject_too_many():
    text = "，".join(f"T{i} 占用 [{i},{i + 1})" for i in range(1, 10))
    assert _reasons(converse(Q, {"window_fix": text}, store=EMPTY)) == ["too_many"]


def test_half_bad_batch_injects_nothing():
    """一条坏就整批不收：半批注入会让人以为全收下了。"""
    p = converse(Q, {"window_fix": "T1 占用 [0,5)，T2 占用 [9,8)"}, store=EMPTY)
    assert _reasons(p) == ["bad_window"]
    assert not (p.get("supplied_facts") or [])


# ---------------------------------------------------------------- 不污染原库
def test_original_store_untouched():
    converse(Q, {"window_fix": "T1 占用 [0,5)，T2 占用 [3,8)"}, store=EMPTY)
    r = answer(Q, store=EMPTY)
    assert r.codes == ("unbound",)
    assert r.detail["missing"][0]["slot"] == "window_fix"


# ---------------------------------------------------------------- 收尾那条路
def test_other_trains_answering_with_a_window_is_recorded():
    """问「还有别的车吗」时回一条窗：要当数据收下，否则永远卡在这一格。"""
    s = ClarifySession(Q, store=EMPTY)
    s.ask()
    s.supply("T1 占用 [0,5)")
    p = s.supply("T2 占用 [3,8)")
    assert p["action"] == "explain"
    assert "Occupancy(T2, Section_BC, 3, 8)" in (p.get("supplied_facts") or [])


def test_without_store_old_text_path_kept():
    """没有数据源时用户的话就是唯一证据，仍追加到题面——不许改成补事实。"""
    p = converse("B—C 区段容量为 1，是否超容量？",
                 {"window_fix": ["T1 占用 [0,5)", "T2 占用 [3,8)"]})
    assert p["verdict"] == "CONFLICT"
    assert not (p.get("supplied_facts") or [])
