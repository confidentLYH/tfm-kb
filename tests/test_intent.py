"""N22：题面不给数值时，也要认出"这是一道容量/间隔题"。

为什么必须做：N19 建了"题面 > 库"的阈值来源，"库"那一档要靠**题面没给值**才会被用到。
可 `check_text` 原本要求题面出现 `容量 1` 这样的数值才认成容量题，于是库里的值永远轮不上，
N19/N21 的能力在 `explain` 上是死代码。

改法保守：只认**明确提问/判定句式**（是否、够不够、满足、违规……）+ 关键词，二者同时出现
才算意图。陈述句（"列车容量是 500 人"）不因此变成检查题——那属于编译层。
"""

from __future__ import annotations

from tfm.check import check_text
from tfm.explain.answer import answer
from tfm.knowledge.facts import Fact, FactStore
from tfm.tsrl import parse

BC = "Section_BC"
OCC = ("Occupancy(T1, Section_BC, 10, 20)", "Occupancy(T2, Section_BC, 18, 23)")


def _store(*facts: str) -> FactStore:
    s = FactStore()
    for f in facts:
        s.add(Fact.from_ast(parse(f"fact {f};")[0].atom))
    return s


# ------------------------------------------------------------------ 意图识别

def test_capacity_question_without_value_is_recognised():
    r = check_text("区段B—C是否满足容量约束？")
    assert r.kind == "capacity" and r.status == "NOT_APPLICABLE"
    assert "容量值" in r.note


def test_gap_question_without_value_is_recognised():
    r = check_text("区段B—C的占用间隔是否满足要求？")
    assert r.kind == "gap" and "间隔值" in r.note


def test_plain_statement_about_capacity_is_not_a_check():
    """陈述句不该被当成检查题：这是编译器/其他层的事，不是本层。"""
    assert check_text("本系统容量充足，无需调整。").kind == "none"


def test_value_in_text_still_wins():
    r = check_text("区段B—C容量为 1，T1 占用[10,20)，T2 占用[18,23)，是否满足容量？")
    assert r.kind == "capacity" and r.status == "CONFLICT"


# ------------------------------------------------------------------ 端到端：库里终于用得上

def test_explain_uses_kb_value_when_text_has_none():
    s = _store(*OCC, "HasSectionCapacity(Section_BC, 1)")
    a = answer("区段B—C是否满足容量约束？", store=s)
    assert a.action == "explain"
    assert any("check:source=kb" == t for t in a.trace)


def test_explain_reports_threshold_conflict_as_question():
    s = _store(*OCC, "HasSectionCapacity(Section_BC, 1)", "HasSectionCapacity(Section_BC, 3)")
    a = answer("区段B—C是否满足容量约束？", store=s)
    assert a.action == "clarify"
    assert a.codes == ("threshold_conflict",)
    assert "1" in a.text and "3" in a.text


def test_explain_asks_for_value_when_kb_has_none():
    s = _store(*OCC)
    a = answer("区段B—C是否满足容量约束？", store=s)
    assert a.action == "clarify"
    assert "容量" in a.text
    # 不能退化成"谓词或句式未实现"这种误判措辞
    assert "未实现" not in a.text
