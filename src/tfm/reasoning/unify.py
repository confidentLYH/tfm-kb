"""合一与项替换（M07 的基础算子）。

只使用 P1 的 AST 作为唯一项模型：`Var / Const / Num / Str / Bool / Nil / Func`。
不引入第二套 term 类型，避免 P1 与 P2 之间反复转换（见 docs/P2_DESIGN.md §3.3）。
"""

from __future__ import annotations

from ..tsrl import ast as A

Binding = dict

#: 同一次合一允许的最大递归深度（防止极端构造拖垮解释器）
MAX_UNIFY_DEPTH = 200


def walk(term: A.Term, binding: Binding) -> A.Term:
    """沿绑定表解引用（变量链）。"""
    seen = 0
    while isinstance(term, A.Var) and term.name in binding:
        term = binding[term.name]
        seen += 1
        if seen > MAX_UNIFY_DEPTH:
            raise RecursionError("变量绑定链过深，疑似循环")
    return term


def unify(pattern: A.Term, term: A.Term, binding: Binding | None = None,
          depth: int = 0) -> Binding | None:
    """把 `pattern` 与 `term` 合一，成功返回新的绑定表，失败返回 None。

    规则：
    - 变量可绑定任何项（含另一个变量）；`_` 不绑定；
    - `Func` 需同名同元数，逐参数合一；
    - 其余字面量按值与类型相等比较（`1` 与 `1.0` 在数值上相等，但 `is_int` 不同，
      按 TSRL 的类型区分视为不同项，避免 int32/float32 混淆）。
    """
    if binding is None:
        binding = {}
    if depth > MAX_UNIFY_DEPTH:
        return None

    pattern = walk(pattern, binding)
    term = walk(term, binding)

    if isinstance(pattern, A.Var):
        if pattern.name == "_":
            return binding
        new = dict(binding)
        new[pattern.name] = term
        return new
    if isinstance(term, A.Var):
        if term.name == "_":
            return binding
        new = dict(binding)
        new[term.name] = pattern
        return new

    if isinstance(pattern, A.Func) or isinstance(term, A.Func):
        if not (isinstance(pattern, A.Func) and isinstance(term, A.Func)):
            return None
        if pattern.name != term.name or len(pattern.args) != len(term.args):
            return None
        b = dict(binding)
        for p, t in zip(pattern.args, term.args):
            b = unify(p, t, b, depth + 1)
            if b is None:
                return None
        return b

    if type(pattern) is not type(term):
        return None
    if isinstance(pattern, A.Num):
        return binding if (pattern.value == term.value and pattern.is_int == term.is_int) else None
    if isinstance(pattern, A.Const):
        return binding if pattern.name == term.name else None
    if isinstance(pattern, A.Str):
        return binding if pattern.value == term.value else None
    if isinstance(pattern, A.Bool):
        return binding if pattern.value == term.value else None
    if isinstance(pattern, A.Nil):
        return binding
    return None


def substitute(term: A.Term, binding: Binding, depth: int = 0) -> A.Term:
    """用绑定表替换变量，返回新项（不修改原 AST）。"""
    if depth > MAX_UNIFY_DEPTH:
        raise RecursionError("项替换过深")
    if isinstance(term, A.Var):
        if term.name in binding:
            return substitute(binding[term.name], binding, depth + 1)
        return term
    if isinstance(term, A.Func):
        return A.Func(term.name, tuple(substitute(a, binding, depth + 1) for a in term.args))
    if isinstance(term, A.Binary):
        return A.Binary(term.op, substitute(term.left, binding, depth + 1),
                        substitute(term.right, binding, depth + 1))
    if isinstance(term, A.Unary):
        return A.Unary(term.op, substitute(term.operand, binding, depth + 1))
    if isinstance(term, A.Not):
        return A.Not(substitute(term.operand, binding, depth + 1))
    if isinstance(term, A.Logical):
        return A.Logical(term.op, tuple(substitute(i, binding, depth + 1) for i in term.items))
    if isinstance(term, A.Quant):
        inner = {k: v for k, v in binding.items() if k != term.var}
        return A.Quant(term.kind, term.var, substitute(term.body, inner, depth + 1))
    if isinstance(term, A.ListLit):
        return A.ListLit(tuple(substitute(i, binding, depth + 1) for i in term.items))
    if isinstance(term, A.DictLit):
        return A.DictLit(tuple((substitute(k, binding, depth + 1), substitute(v, binding, depth + 1))
                               for k, v in term.pairs))
    if isinstance(term, A.Index):
        return A.Index(substitute(term.target, binding, depth + 1),
                       substitute(term.key, binding, depth + 1))
    return term
