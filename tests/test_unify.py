"""合一测试（M07 基础算子）。"""

from __future__ import annotations

from tfm.reasoning import substitute, unify
from tfm.tsrl import ast as A


V = lambda n: A.Var(n)          # noqa: E731
C = lambda n: A.Const(n)        # noqa: E731
N = lambda v: A.Num(v, True)    # noqa: E731
F = lambda n, *a: A.Func(n, tuple(a))   # noqa: E731


def test_variable_binds():
    b = unify(V("v"), C("Car1"))
    assert b == {"v": C("Car1")}


def test_constant_must_match():
    assert unify(C("Car1"), C("Car2")) is None
    assert unify(C("Car1"), C("Car1")) == {}


def test_nested_function_unify():
    b = unify(F("HasSpeed", V("v"), V("s")), F("HasSpeed", C("Car1"), N(30)))
    assert b["v"] == C("Car1") and b["s"] == N(30)


def test_arity_or_name_mismatch():
    assert unify(F("P", V("x")), F("P", N(1), N(2))) is None
    assert unify(F("P", V("x")), F("Q", N(1))) is None


def test_repeated_variable_consistency():
    assert unify(F("Eq", V("x"), V("x")), F("Eq", N(1), N(2))) is None
    assert unify(F("Eq", V("x"), V("x")), F("Eq", N(1), N(1))) == {"x": N(1)}


def test_int_float_not_unified():
    """int32 与 float32 是不同类型：`1` 不等于 `1.0`。"""
    assert unify(N(1), A.Num(1, False)) is None


def test_wildcard_no_binding():
    assert unify(V("_"), C("Car1")) == {}


def test_variable_to_variable():
    b = unify(V("x"), V("y"))
    assert b == {"y": V("x")} or b == {"x": V("y")}


def test_substitute_deep():
    binding = {"v": C("Car1"), "s": N(30)}
    t = F("HasSpeed", V("v"), V("s"))
    assert substitute(t, binding) == F("HasSpeed", C("Car1"), N(30))


def test_substitute_in_expression():
    t = A.Binary(">", V("s"), N(120))
    assert substitute(t, {"s": N(130)}) == A.Binary(">", N(130), N(120))


def test_substitute_leaves_constants():
    assert substitute(F("On", C("Car1"), C("Road_A")), {"x": N(1)}) == F("On", C("Car1"), C("Road_A"))
