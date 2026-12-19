"""TSRL 抽象语法树。

分三组：
- 项（Term）：变量、常量、数、字符串、布尔、空值、函词、算术/比较表达式；
- 公式（Formula）：在项的基础上增加 `Not` / `Logical` / `Quant`，用于规则体与询问；
- 语句（Statement）：`fact` / `relation` / `rule` / `ask` / `tell` / `let` / 赋值 /
  知识库操作 / `print` / 类与模块声明。

所有节点不可变（frozen），便于缓存与哈希；位置信息只记在语句上，
项级错误由语义检查按语句定位。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator


# ---------------------------------------------------------------- 项与公式


@dataclass(frozen=True)
class Term:
    """所有项/公式节点的基类（仅用于类型标注）。"""


@dataclass(frozen=True)
class Var(Term):
    name: str

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class Const(Term):
    """实体常量（首字母大写或含下划线的标识符），如 Train_T001、A_CBD。"""

    name: str

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class Num(Term):
    value: float | int
    is_int: bool = True

    def __str__(self) -> str:
        if self.is_int:
            return str(int(self.value))
        text = f"{float(self.value):.6f}".rstrip("0").rstrip(".")
        return text or "0"


@dataclass(frozen=True)
class Str(Term):
    value: str

    def __str__(self) -> str:
        return '"' + self.value.replace("\\", "\\\\").replace('"', '\\"') + '"'


@dataclass(frozen=True)
class Bool(Term):
    value: bool

    def __str__(self) -> str:
        return "true" if self.value else "false"


@dataclass(frozen=True)
class Nil(Term):
    def __str__(self) -> str:
        return "nil"


@dataclass(frozen=True)
class Func(Term):
    """函词/谓词式项：`Name(args)`；零元谓词用 `args=()`。"""

    name: str
    args: tuple[Term, ...] = ()

    def __str__(self) -> str:
        return f"{self.name}(" + ", ".join(str(a) for a in self.args) + ")"


@dataclass(frozen=True)
class Unary(Term):
    op: str          # '-', 'not', '!'
    operand: Term

    def __str__(self) -> str:
        return f"{self.op} {self.operand}"


@dataclass(frozen=True)
class Binary(Term):
    """算术或比较运算。"""

    op: str          # + - * / // % ** > < >= <= == !=
    left: Term
    right: Term

    def __str__(self) -> str:
        return f"({self.left} {self.op} {self.right})"


@dataclass(frozen=True)
class Not(Term):
    operand: Term

    def __str__(self) -> str:
        return f"not {self.operand}"


@dataclass(frozen=True)
class Logical(Term):
    """合取/析取（n 元，扁平存放）。"""

    op: str                      # 'and' | 'or'
    items: tuple[Term, ...]

    def __str__(self) -> str:
        sep = " and " if self.op == "and" else " or "
        return "(" + sep.join(str(i) for i in self.items) + ")"


@dataclass(frozen=True)
class Quant(Term):
    """量词：`forall x (…)` / `exists x (…)`。"""

    kind: str                    # 'forall' | 'exists'
    var: str
    body: Term

    def __str__(self) -> str:
        return f"{self.kind} {self.var} ({self.body})"


@dataclass(frozen=True)
class ListLit(Term):
    """表字面量（标准 §5.5.1），如 `[Car1, Car2]`，空表为 `[]`。"""

    items: tuple[Term, ...] = ()

    def __str__(self) -> str:
        return "[" + ", ".join(str(i) for i in self.items) + "]"


@dataclass(frozen=True)
class DictLit(Term):
    """字典字面量（标准 §5.5.2），如 `{1: "green", 2: "red"}`。"""

    pairs: tuple[tuple[Term, Term], ...] = ()

    def __str__(self) -> str:
        inner = ", ".join(f"{k}: {v}" for k, v in self.pairs)
        return "{" + inner + "}"


@dataclass(frozen=True)
class Index(Term):
    """索引/键访问：`a[i]`、`d[k]`。"""

    target: Term
    key: Term

    def __str__(self) -> str:
        return f"{self.target}[{self.key}]"


# ---------------------------------------------------------------- 语句


@dataclass(frozen=True)
class Statement:
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Fact(Statement):
    atom: Func = None            # type: ignore[assignment]
    kind: str = "fact"           # fact | relation
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Rule(Statement):
    """规则。

    `rule_id` / `rule_name` / `priority` / `category` 对应 T/ITS 0293.4 §7.1 表1 的规则五要素，
    语法为可选前缀与可选尾段（见 docs/TSRL_GRAMMAR.md §3.1、决策 D-17）。
    """

    head: Func = None            # type: ignore[assignment]
    body: Term = None            # type: ignore[assignment]
    rule_id: str = ""
    rule_name: str = ""
    priority: int = 0
    category: str = ""
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Ask(Statement):
    goals: tuple[Term, ...] = ()
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Tell(Statement):
    goals: tuple[Term, ...] = ()
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Let(Statement):
    calls: tuple[Func, ...] = ()
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Assign(Statement):
    target: Term = None          # type: ignore[assignment]
    expr: Term = None            # type: ignore[assignment]
    mode: str = "="              # '=' 新建引用 | 'is' 同址
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class KbOp(Statement):
    """知识库操作：asserta / assertz / retract。"""

    mode: str = "assertz"
    atom: Func = None            # type: ignore[assignment]
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Select(Statement):
    pred: str = ""
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Print(Statement):
    expr: Term = None            # type: ignore[assignment]
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class ActionDecl(Statement):
    atom: Func = None            # type: ignore[assignment]
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class FunDecl(Statement):
    name: str = ""
    params: tuple[str, ...] = ()      # 形参名（类型在类体内由签名给出）
    expr: Term = None                 # type: ignore[assignment]
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class ClassDecl(Statement):
    name: str = ""
    super_name: str | None = None
    members: tuple[Statement, ...] = ()
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class ModuleDecl(Statement):
    name: str = ""
    body: tuple[Statement, ...] = ()
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


@dataclass(frozen=True)
class CategoryDecl(Statement):
    name: str = ""
    body: tuple[Statement, ...] = ()
    line: int = field(default=0, compare=False)
    col: int = field(default=0, compare=False)


# ---------------------------------------------------------------- 工具


def iter_statements(statements, *, recursive: bool = True,
                    include_class_members: bool = False) -> Iterator["Statement"]:
    """按源序展开语句，必要时下钻 `module`/`category`/`class` 的体。

    存在的理由：解析器把嵌套体留在 `body`/`members` 里，而**术语库编译会下钻、
    事实库与规则库却只看顶层**。于是写在 `module {}` 里的规则会被静默忽略——
    编译通过、规则数为 0。这个函数是让两边口径一致的唯一入口。

    `include_class_members` 默认关闭：类体里的裸原子是**声明**（属性/谓词），
    不是断言，事实库不该把它们当事实收下。规则库则要打开——类体里可以写规则。
    """
    for s in statements:
        yield s
        if not recursive:
            continue
        if isinstance(s, (ModuleDecl, CategoryDecl)):
            yield from iter_statements(s.body, recursive=recursive,
                                       include_class_members=include_class_members)
        elif isinstance(s, ClassDecl) and include_class_members:
            yield from iter_statements(s.members, recursive=recursive,
                                       include_class_members=include_class_members)


def iter_subterms(term: Term) -> Iterator[Term]:
    """深度优先遍历一个项/公式中的所有子项（含自身）。"""
    yield term
    if isinstance(term, Func):
        for a in term.args:
            yield from iter_subterms(a)
    elif isinstance(term, Unary):
        yield from iter_subterms(term.operand)
    elif isinstance(term, (Binary,)):
        yield from iter_subterms(term.left)
        yield from iter_subterms(term.right)
    elif isinstance(term, Not):
        yield from iter_subterms(term.operand)
    elif isinstance(term, Logical):
        for i in term.items:
            yield from iter_subterms(i)
    elif isinstance(term, Quant):
        yield from iter_subterms(term.body)
    elif isinstance(term, ListLit):
        for i in term.items:
            yield from iter_subterms(i)
    elif isinstance(term, DictLit):
        for k, v in term.pairs:
            yield from iter_subterms(k)
            yield from iter_subterms(v)
    elif isinstance(term, Index):
        yield from iter_subterms(term.target)
        yield from iter_subterms(term.key)


def free_vars(term: Term, bound: frozenset[str] = frozenset()) -> set[str]:
    """求项的未约束变量（考虑量词绑定与下划线匿名变量）。"""
    out: set[str] = set()
    if isinstance(term, Var):
        if term.name != "_" and term.name not in bound:
            out.add(term.name)
    elif isinstance(term, Func):
        for a in term.args:
            out |= free_vars(a, bound)
    elif isinstance(term, Unary):
        out |= free_vars(term.operand, bound)
    elif isinstance(term, Binary):
        out |= free_vars(term.left, bound) | free_vars(term.right, bound)
    elif isinstance(term, Not):
        out |= free_vars(term.operand, bound)
    elif isinstance(term, Logical):
        for i in term.items:
            out |= free_vars(i, bound)
    elif isinstance(term, Quant):
        out |= free_vars(term.body, bound | {term.var})
    elif isinstance(term, ListLit):
        for i in term.items:
            out |= free_vars(i, bound)
    elif isinstance(term, DictLit):
        for k, v in term.pairs:
            out |= free_vars(k, bound) | free_vars(v, bound)
    elif isinstance(term, Index):
        out |= free_vars(term.target, bound) | free_vars(term.key, bound)
    return out


def is_ground(term: Term) -> bool:
    """项是否不含变量（下划线视为变量）。"""
    if isinstance(term, Var):
        return False
    if isinstance(term, Func):
        return all(is_ground(a) for a in term.args)
    if isinstance(term, Unary):
        return is_ground(term.operand)
    if isinstance(term, Binary):
        return is_ground(term.left) and is_ground(term.right)
    if isinstance(term, Not):
        return is_ground(term.operand)
    if isinstance(term, Logical):
        return all(is_ground(i) for i in term.items)
    if isinstance(term, Quant):
        return is_ground(term.body)
    if isinstance(term, ListLit):
        return all(is_ground(i) for i in term.items)
    if isinstance(term, DictLit):
        return all(is_ground(k) and is_ground(v) for k, v in term.pairs)
    if isinstance(term, Index):
        return is_ground(term.target) and is_ground(term.key)
    return True
