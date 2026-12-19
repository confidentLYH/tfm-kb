"""AST → TSRL 文本。

用途：
1. 往返测试（parse → print → parse，AST 应等价）；
2. 诊断与界面展示；
3. 后续 P4 的"模型输出规范化"也需要一个确定性的打印器。

打印风格只做一种：单语句形式（不使用 `<fact>` 块），以便逐行比对。
"""

from __future__ import annotations

from . import ast as A


#: 打印优先级（数值越大结合越紧），与 parser._BP 保持一致
_PREC = {
    "<=>": 1,
    "=>": 2,
    "or": 3,
    "and": 4,
    "not": 5,
    "==": 6, "!=": 6, ">": 6, "<": 6, ">=": 6, "<=": 6,
    "+": 7, "-": 7,
    "*": 8, "/": 8, "//": 8, "%": 8,
    "pow": 10,
}
_ATOM_PREC = 99
_UNARY_PREC = 9


def term_to_text(term: A.Term) -> str:
    """项/公式 → 文本。只在与语序冲突时加括号，保证"能读"且"可回读"。"""
    return _fmt(term, 0)


def _fmt(term: A.Term, min_prec: int) -> str:
    prec = _prec_of(term)
    text = _fmt_bare(term)
    return f"({text})" if prec < min_prec else text


def _prec_of(term: A.Term) -> int:
    if isinstance(term, A.Binary):
        return _PREC.get(term.op, 6)
    if isinstance(term, A.Logical):
        return _PREC[term.op]
    if isinstance(term, A.Not):
        return _PREC["not"]
    if isinstance(term, A.Unary):
        return _UNARY_PREC
    return _ATOM_PREC


def _fmt_bare(term: A.Term) -> str:
    if isinstance(term, A.Func):
        if not term.args:
            return term.name
        return f"{term.name}(" + ", ".join(term_to_text(a) for a in term.args) + ")"
    if isinstance(term, A.Binary):
        p = _prec_of(term)
        right_min = p if term.op == "**" else p + 1   # ** 右结合
        return f"{_fmt(term.left, p)} {term.op} {_fmt(term.right, right_min)}"
    if isinstance(term, A.Unary):
        return f"{term.op}{_fmt(term.operand, _UNARY_PREC)}"
    if isinstance(term, A.Not):
        return f"not {_fmt(term.operand, _PREC['not'])}"
    if isinstance(term, A.Logical):
        p = _prec_of(term)
        sep = " and " if term.op == "and" else " or "
        return sep.join(_fmt(i, p) for i in term.items)
    if isinstance(term, A.Quant):
        return f"{term.kind} {term.var} {_fmt(term.body, _PREC['not'])}"
    if isinstance(term, A.ListLit):
        return "[" + ", ".join(term_to_text(i) for i in term.items) + "]"
    if isinstance(term, A.DictLit):
        return "{" + ", ".join(f"{term_to_text(k)}: {term_to_text(v)}" for k, v in term.pairs) + "}"
    if isinstance(term, A.Index):
        return f"{term_to_text(term.target)}[{term_to_text(term.key)}]"
    if isinstance(term, A.Num):
        if term.is_int:
            return str(int(term.value))
        f = float(term.value)
        return f"{int(f)}.0" if f == int(f) else repr(f)
    if isinstance(term, A.Str):
        return '"' + term.value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(term, A.Bool):
        return "true" if term.value else "false"
    if isinstance(term, A.Nil):
        return "nil"
    return str(term)


def statement_to_text(st: A.Statement, indent: int = 0, bare: bool = False) -> str:
    pad = " " * indent
    if isinstance(st, A.Fact):
        # 类体内的属性/关系是"声明"，按标准 §6.2 不带 fact 前缀；
        # 但 functional / relation 是语义标记，必须保留，否则回读会丢失函数性约束
        if bare and st.kind == "fact":
            return f"{pad}{term_to_text(st.atom)};"
        return f"{pad}{st.kind} {term_to_text(st.atom)};"
    if isinstance(st, A.Rule):
        prefix = "rule"
        if st.rule_id and st.rule_name:
            prefix += f" {st.rule_id} <{st.rule_name}>"
        elif st.rule_id:
            prefix += f" {st.rule_id}"
        tail = ""
        if st.priority:
            tail += f" priority {st.priority}"
        if st.category:
            tail += f" category {st.category}"
        return f"{pad}{prefix} {term_to_text(st.head)} :- {term_to_text(st.body)}{tail};"
    if isinstance(st, A.Ask):
        return f"{pad}ask " + ", ".join(term_to_text(g) for g in st.goals) + ";"
    if isinstance(st, A.Tell):
        return f"{pad}tell " + ", ".join(term_to_text(g) for g in st.goals) + ";"
    if isinstance(st, A.Let):
        return f"{pad}let " + ", ".join(term_to_text(c) for c in st.calls) + ";"
    if isinstance(st, A.Assign):
        return f"{pad}{term_to_text(st.target)} {st.mode} {term_to_text(st.expr)};"
    if isinstance(st, A.KbOp):
        return f"{pad}{st.mode}({term_to_text(st.atom)});"
    if isinstance(st, A.Select):
        return f"{pad}select({st.pred});"
    if isinstance(st, A.Print):
        return f"{pad}print {term_to_text(st.expr)};"
    if isinstance(st, A.ActionDecl):
        return f"{pad}action {term_to_text(st.atom)};"
    if isinstance(st, A.FunDecl):
        return f"{pad}fun {st.name}({', '.join(st.params)}) = {term_to_text(st.expr)};"
    if isinstance(st, A.ClassDecl):
        sup = f"({st.super_name})" if st.super_name else ""
        inner = "\n".join(statement_to_text(m, indent + 4, bare=True) for m in st.members)
        return f"{pad}class {st.name}{sup} {{\n{inner}\n{pad}}};"
    if isinstance(st, A.ModuleDecl):
        inner = "\n".join(statement_to_text(m, indent + 4) for m in st.body)
        return f"{pad}module {st.name} {{\n{inner}\n{pad}}};"
    if isinstance(st, A.CategoryDecl):
        inner = "\n".join(statement_to_text(m, indent + 4) for m in st.body)
        return f"{pad}category {st.name} {{\n{inner}\n{pad}}};"
    return f"{pad}/* 未支持的语句：{type(st).__name__} */"


def program_to_text(statements: list[A.Statement]) -> str:
    return "\n".join(statement_to_text(st) for st in statements)
