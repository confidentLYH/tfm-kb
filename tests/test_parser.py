"""语法分析测试：覆盖标准 §6.1（事实/规则/询问/告知/操作）与 §6.2（类构造）。"""

from __future__ import annotations

import pytest

from tfm.tsrl import ast as A
from tfm.tsrl.errors import TsrlSyntaxError
from tfm.tsrl.parser import parse


def one(src: str) -> A.Statement:
    st = parse(src)
    assert len(st) == 1, f"应只有一条语句：{st}"
    return st[0]


# ---------------------------------------------------------------- 事实


def test_single_fact():
    st = one("fact HasSpeed(Car1, 30);")
    assert isinstance(st, A.Fact)
    assert st.kind == "fact"
    assert st.atom.name == "HasSpeed"
    assert st.atom.args[0] == A.Const("Car1")
    assert st.atom.args[1] == A.Num(30, True)


def test_fact_block():
    st = parse("<fact>\nHasSpeed(Car1, 30);\nOn(Car1, Road_A);\n</fact>")
    assert len(st) == 2
    assert all(isinstance(s, A.Fact) for s in st)
    assert st[1].atom.name == "On"


def test_relation_statement():
    st = one("relation Connects(Route_A, A_CBD);")
    assert isinstance(st, A.Fact)
    assert st.kind == "relation"


def test_zero_arity_fact_and_predicate():
    st = one("fact IsReady;")
    assert st.atom.args == ()


# ---------------------------------------------------------------- 规则


def test_rule_with_implication():
    st = one("rule TrainOverSpeed(v) :- HasTrainSpeed(v, s), s > 120;")
    assert isinstance(st, A.Rule)
    assert st.head.name == "TrainOverSpeed"
    body = st.body
    assert isinstance(body, A.Logical) and body.op == "and"
    assert len(body.items) == 2
    assert body.items[1] == A.Binary(">", A.Var("s"), A.Num(120, True))


def test_rule_with_if_keyword():
    st = one("rule Fast(v) if HasTrainSpeed(v, s), s > 120;")
    assert isinstance(st, A.Rule)


def test_rule_in_block():
    st = parse("<rule>\nFast(v) :- HasSpeed(v, s), s > 100;\n</rule>")
    assert len(st) == 1 and isinstance(st[0], A.Rule)


def test_ampersand_and_comma_are_equivalent():
    a = one("rule R(v) :- IsTrain(v) & IsMoving(v);")
    b = one("rule R(v) :- IsTrain(v), IsMoving(v);")
    c = one("rule R(v) :- IsTrain(v) and IsMoving(v);")
    assert a.body == b.body == c.body


def test_disjunction_with_pipe_and_or():
    a = one("rule R(v) :- IsTrain(v) | IsBus(v);")
    b = one("rule R(v) :- IsTrain(v) or IsBus(v);")
    assert a.body == b.body
    assert isinstance(a.body, A.Logical) and a.body.op == "or"


# ---------------------------------------------------------------- 询问与告知


def test_ask_single_and_block():
    st = one("ask HasSpeed(Car1, s);")
    assert isinstance(st, A.Ask) and len(st.goals) == 1
    st = parse("<ask>\nHasSpeed(Car1, s);\nOn(Car1, r);\n</ask>")
    assert isinstance(st[0], A.Ask) and len(st[0].goals) == 2


def test_tell_block():
    st = parse("<tell>\nHasSpeed(Car1, 35);\n</tell>")
    assert isinstance(st[0], A.Tell)


# ---------------------------------------------------------------- 操作


def test_let_multiple_calls():
    st = one('let LetDispatchingCommand(Train_T001, "hold"), LetNotify(Train_T002);')
    assert isinstance(st, A.Let)
    assert [c.name for c in st.calls] == ["LetDispatchingCommand", "LetNotify"]


def test_select_statement():
    st = one("select(HasSpeed);")
    assert isinstance(st, A.Select) and st.pred == "HasSpeed"


@pytest.mark.parametrize("src,kind", [
    ("asserta(HasSpeed(Car1, 30));", "asserta"),
    ("assertz HasSpeed(Car1, 30);", "assertz"),
    ("retract(HasSpeed(Car1, 30));", "retract"),
])
def test_kb_operations(src: str, kind: str):
    st = one(src)
    assert isinstance(st, A.KbOp) and st.mode == kind
    assert st.atom.name == "HasSpeed"


def test_assignment_equals_and_is():
    a = one("x = 1;")
    b = one("Vehicle(Car2) is Vehicle(Car1);")
    assert isinstance(a, A.Assign) and a.mode == "=" and a.target == A.Var("x")
    assert isinstance(b, A.Assign) and b.mode == "is"


def test_print_expression():
    st = one("print 3 + 4 * 2;")
    assert isinstance(st, A.Print)
    assert st.expr == A.Binary("+", A.Num(3, True), A.Binary("*", A.Num(4, True), A.Num(2, True)))
    st2 = one("print(HasSpeed(Car1, s));")
    assert isinstance(st2, A.Print)


# ---------------------------------------------------------------- 类与模块


def test_class_with_super_and_members():
    src = """
    class Vehicle { HasSpeed(Vehicle, Float); };
    class Train(Vehicle) {
        HasTrainSpeed(Train, Float);
        TrainOverSpeed(v) :- HasTrainSpeed(v, s), s > 120;
    };
    """
    st = parse(src)
    assert len(st) == 2
    cls = st[1]
    assert isinstance(cls, A.ClassDecl)
    assert cls.name == "Train" and cls.super_name == "Vehicle"
    assert len(cls.members) == 2
    assert isinstance(cls.members[0], A.Fact)
    assert isinstance(cls.members[1], A.Rule)


def test_class_without_trailing_semicolon():
    st = parse("class A { B(A, Float); }")
    assert isinstance(st[0], A.ClassDecl)


def test_module_and_category_nesting():
    src = "module Rail { category Veh { class Train(Vehicle) { HasTrainSpeed(Train, Float); }; } }"
    st = parse(src)
    mod = st[0]
    assert isinstance(mod, A.ModuleDecl) and mod.name == "Rail"
    cat = mod.body[0]
    assert isinstance(cat, A.CategoryDecl) and cat.name == "Veh"
    assert isinstance(cat.body[0], A.ClassDecl)


def test_fun_declaration():
    st = one("fun SpeedRatio(v, s) = s / 100;")
    assert isinstance(st, A.FunDecl)
    assert st.params == ("v", "s")


# ---------------------------------------------------------------- 错误


@pytest.mark.parametrize("src", [
    "fact HasSpeed(Car1, 30)",        # 缺分号
    "<fact>\nHasSpeed(Car1, 30);",    # 块未闭合
    "class A { HasSpeed(A, Float);",  # 类未闭合
    "HasSpeed(Car1, 30);",            # 裸表达式
    "if x;",                          # 关键字不能作语句开头
])
def test_syntax_errors(src: str):
    with pytest.raises(TsrlSyntaxError):
        parse(src)


def test_error_has_line_and_snippet():
    with pytest.raises(TsrlSyntaxError) as ei:
        parse("fact P(1);\nfact Q(2)")
    assert ei.value.line == 2
    assert ei.value.snippet.strip().startswith("fact Q(2)")


def test_empty_program():
    assert parse("") == []
    assert parse("# 只有注释\n") == []
