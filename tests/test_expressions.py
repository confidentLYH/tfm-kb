"""表达式与运算符优先级测试（标准 §5.6 表 2–表 5）。"""

from __future__ import annotations

import pytest

from tfm.tsrl import ast as A
from tfm.tsrl.parser import parse, Parser
from tfm.tsrl.lexer import tokenize


def expr(src: str) -> A.Term:
    p = Parser(tokenize(src), src)
    return p.parse_expr(0)


def test_arithmetic_precedence():
    assert expr("1 + 2 * 3") == A.Binary(
        "+", A.Num(1, True), A.Binary("*", A.Num(2, True), A.Num(3, True))
    )


def test_parentheses_override():
    assert expr("(1 + 2) * 3") == A.Binary(
        "*", A.Binary("+", A.Num(1, True), A.Num(2, True)), A.Num(3, True)
    )


def test_power_is_right_associative():
    assert expr("2 ** 3 ** 2") == A.Binary(
        "**", A.Num(2, True), A.Binary("**", A.Num(3, True), A.Num(2, True))
    )


def test_unary_minus_binds_weaker_than_power():
    """`-2 ** 2` 解析为 -(2 ** 2)，与数学惯例一致。"""
    node = expr("-2 ** 2")
    assert isinstance(node, A.Unary) and node.op == "-"
    assert isinstance(node.operand, A.Binary) and node.operand.op == "**"


def test_comparison_lower_than_arithmetic():
    assert expr("x + 1 > 2") == A.Binary(
        ">", A.Binary("+", A.Var("x"), A.Num(1, True)), A.Num(2, True)
    )


def test_not_binds_tighter_than_and():
    node = expr("not IsTrain(v) and IsMoving(v)")
    assert isinstance(node, A.Logical) and node.op == "and"
    assert isinstance(node.items[0], A.Not)


def test_and_binds_tighter_than_or():
    node = expr("P(x) or Q(x) and R(x)")
    assert isinstance(node, A.Logical) and node.op == "or"
    assert isinstance(node.items[1], A.Logical) and node.items[1].op == "and"


def test_implication_is_right_associative_and_loosest():
    node = expr("P(x) => Q(x) => R(x)")
    assert node == A.Binary("=>", A.Func("P", (A.Var("x"),)),
                            A.Binary("=>", A.Func("Q", (A.Var("x"),)), A.Func("R", (A.Var("x"),))))


def test_iff_has_lowest_precedence():
    node = expr("P(x) <=> Q(x)")
    assert isinstance(node, A.Binary) and node.op == "<=>"


def test_conjunction_flattened():
    node = expr("P(x) and Q(x) and R(x)")
    assert isinstance(node, A.Logical) and len(node.items) == 3


def test_quantifier_parsing():
    node = expr("forall x IsTrain(x)")
    assert isinstance(node, A.Quant) and node.kind == "forall" and node.var == "x"
    node2 = expr("exists y IsStation(y)")
    assert isinstance(node2, A.Quant) and node2.kind == "exists"


def test_list_and_dict_literals():
    assert expr("[Car1, Car2]") == A.ListLit((A.Const("Car1"), A.Const("Car2")))
    assert expr("[]") == A.ListLit(())
    d = expr('{1: "green", 2: "red"}')
    assert isinstance(d, A.DictLit) and len(d.pairs) == 2


def test_index_access():
    node = expr("queue[0]")
    assert isinstance(node, A.Index)
    assert node.key == A.Num(0, True)


def test_variable_constant_distinction():
    assert expr("v") == A.Var("v")
    assert expr("Car1") == A.Const("Car1")
    assert expr("_") == A.Var("_")


def test_sign_in_number_literal_folded():
    assert expr("-12") == A.Num(-12, True)
    assert expr("-12.5") == A.Num(-12.5, False)


def test_nested_function_terms():
    node = expr("Control(FreightTrain1, TransferTo(TrackC))")
    assert node.name == "Control"
    assert node.args[1] == A.Func("TransferTo", (A.Const("TrackC"),))
