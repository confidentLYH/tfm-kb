"""打印器测试：AST → 文本 → AST 的可逆性（round-trip）。"""

from __future__ import annotations

import pytest

from tfm.tsrl.parser import parse
from tfm.tsrl.printer import program_to_text, statement_to_text, term_to_text
from tfm.tsrl import ast as A

from conftest import RAIL_SOURCE


SAMPLES = [
    "fact HasSpeed(Car1, 30);",
    'fact HasTrainSpeed(Train_T1, 90.5);',
    "ask HasTrainSpeed(Train_T1, s);",
    "ask HasSpeed(Car1, s), On(Car1, Road_A);",
    "rule TrainOverSpeed(v) :- HasTrainSpeed(v, s), s > 120;",
    "rule R(v) :- IsTrain(v) | IsBus(v);",
    "rule R(v) :- IsTrain(v) and not IsBus(v);",
    "rule R(v) :- forall x IsTrain(x);",
    "class Train(Vehicle) { HasTrainSpeed(Train, Float); };",
    "module M { category C { class A { HasX(A, Float); }; } }",
    "relation Connects(Route_A, A_CBD);",
    'let LetHold(Train_T1, "hold");',
    "x = 1;",
    "Train_B is Train_A;",
    "print 3 + 4 * 2;",
    "asserta(HasSpeed(Car1, 30));",
    "select(HasSpeed);",
]


@pytest.mark.parametrize("src", SAMPLES)
def test_roundtrip_text_is_stable(src: str):
    """打印一次后再解析、再打印，文本必须完全一致（幂等）。"""
    stmts = parse(src)
    text1 = program_to_text(stmts)
    stmts2 = parse(text1)
    text2 = program_to_text(stmts2)
    assert text1 == text2
    assert stmts == stmts2


def test_roundtrip_rail_fixture():
    stmts = parse(RAIL_SOURCE)
    text = program_to_text(stmts)
    assert parse(text) == stmts


def test_term_printing_precedence():
    node = A.Binary("+", A.Num(1, True), A.Binary("*", A.Num(2, True), A.Num(3, True)))
    assert term_to_text(node) == "1 + 2 * 3"
    node2 = A.Binary("*", A.Binary("+", A.Num(1, True), A.Num(2, True)), A.Num(3, True))
    assert term_to_text(node2) == "(1 + 2) * 3"


def test_term_printing_literals():
    assert term_to_text(A.Num(-3, True)) == "-3"
    assert term_to_text(A.Num(2.5, False)) == "2.5"
    assert term_to_text(A.Str('a"b')) == '"a\\"b"'
    assert term_to_text(A.Bool(True)) == "true"
    assert term_to_text(A.Nil()) == "nil"
    assert term_to_text(A.ListLit((A.Num(1, True), A.Num(2, True)))) == "[1, 2]"
    assert term_to_text(A.DictLit(((A.Num(1, True), A.Str("g")),))) == '{1: "g"}'


def test_class_body_members_print_without_fact_prefix():
    text = statement_to_text(parse("class A { HasX(A, Float); };")[0])
    assert "fact " not in text
    assert text.endswith("};")
