"""TSRL 术语库（TBox）。

职责：保存类型体系与谓词签名，为语法检查与后续推理提供"这个世界允许说什么"的字典。

依据 T/ITS 0293.1-2025 §4.2/§4.3 与 T/ITS 0293.2-2025 §6.2：
- 五类语义单位：实体、类别、属性、关系、动作；
- 术语库三段式：module → category → class；
- 类构造自动生成 `Is<类名>(entity)`、属性 `Property(entity, value)` 与函词 `Property(entity)`；
- 内置 `Member(entity, classname)`、`PropertyOf(entity[, entity])`、`TypeOf(entity) = classname`、`Subset(sub, super)`。

设计取舍：
- 术语库的**真源是 `.tsrl` 源文件**（`class` / `action` / `relation` 声明），本类只是编译产物；
- 编译器只登记签名，不做推理；类继承闭包在 `is_subtype` 中按需计算。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from . import ast as A

#: 基本类型（标准 §5.4 + 复合类型 §5.5）
BUILTIN_TYPES: tuple[tuple[str, str | None], ...] = (
    ("Any", None),
    ("Entity", "Any"),
    ("Class", "Entity"),
    ("Number", "Entity"),
    ("Int", "Number"),
    ("Float", "Number"),
    ("String", "Entity"),
    ("Bool", "Entity"),
    ("Nil", "Entity"),
    ("List", "Entity"),
    ("Dict", "Entity"),
)

#: §4.2 的五类语义单位
KINDS = ("entity", "category", "attribute", "relation", "action")

#: 内置谓词签名：(名字, 参数类型, 说明)
BUILTIN_SIGNATURES: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("Member", ("Entity", "Class"), "实体是否属于某类"),
    ("TypeOf", ("Entity",), "取实体所属类名（函词，返回 Class）"),
    ("PropertyOf", ("Entity",), "实体是否为某类的属性"),
    ("PropertyOf", ("Entity", "Entity"), "实体 1 是否为实体 2 的属性"),
    ("Subset", ("Class", "Class"), "子类关系"),
    ("Property", ("Entity", "Any"), "属性取值（类构造自动生成）"),
)


@dataclass(frozen=True)
class TypeDef:
    name: str
    super_name: str | None = None
    builtin: bool = False


@dataclass(frozen=True)
class Signature:
    """谓词/函词签名。

    - `kind` 取 §4.2 五类之一；
    - `ret` 非空表示这是**函词**（可出现在项位置）；
    - `domain` 为值域约束，如 `{"min": 0, "max": 200, "unit": "km/h"}`；
    - `source` 记录签名来源（builtin / class 声明 / 显式声明），便于追溯。
    """

    name: str
    params: tuple[str, ...] = ()
    kind: str = "relation"
    ret: str | None = None
    domain: dict | None = None
    source: str = ""

    @property
    def arity(self) -> int:
        return len(self.params)


@dataclass
class CompileReport:
    """类/模块编译结果。"""

    types: list[str] = field(default_factory=list)
    signatures: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)


class Ontology:
    """类型体系 + 签名表。"""

    def __init__(self) -> None:
        self._types: dict[str, TypeDef] = {}
        for name, sup in BUILTIN_TYPES:
            self._types[name] = TypeDef(name, sup, builtin=True)
        self._sigs: dict[tuple[str, int], Signature] = {}
        self._funcs: dict[tuple[str, int], Signature] = {}
        for name, params, _ in BUILTIN_SIGNATURES:
            ret = "Class" if name == "TypeOf" else None
            sig = Signature(name=name, params=params, kind="relation", ret=ret, source="builtin")
            target = self._funcs if ret else self._sigs
            target[(name, len(params))] = sig

    # ------------------------------------------------------------ 类型
    def declare_type(self, name: str, super_name: str | None = "Entity") -> TypeDef:
        existing = self._types.get(name)
        if existing is not None:
            return existing
        sup = super_name if super_name in self._types else "Entity"
        td = TypeDef(name, sup)
        self._types[name] = td
        return td

    def has_type(self, name: str) -> bool:
        return name in self._types

    def type_of(self, name: str) -> TypeDef | None:
        return self._types.get(name)

    def is_subtype(self, child: str, parent: str) -> bool:
        """`child` 是否为 `parent` 的子类型（自反传递闭包）。"""
        seen: set[str] = set()
        cur: str | None = child
        while cur and cur not in seen:
            if cur == parent:
                return True
            seen.add(cur)
            td = self._types.get(cur)
            if td is None:
                return False
            cur = td.super_name
        return False

    def supertypes(self, name: str) -> list[str]:
        out: list[str] = []
        cur = name
        while True:
            td = self._types.get(cur)
            if td is None or td.super_name is None:
                break
            out.append(td.super_name)
            cur = td.super_name
        return out

    # ------------------------------------------------------------ 签名
    def declare_signature(
        self,
        name: str,
        params: tuple[str, ...] | list[str],
        *,
        kind: str = "relation",
        ret: str | None = None,
        domain: dict | None = None,
        source: str = "",
    ) -> Signature:
        params = tuple(params)
        if kind not in KINDS:
            raise ValueError(f"未知的语义单位类型：{kind}（允许：{', '.join(KINDS)}）")
        for p in params:
            if p not in self._types:
                self.declare_type(p)
        if ret and ret not in self._types:
            self.declare_type(ret)
        sig = Signature(name=name, params=params, kind=kind, ret=ret, domain=domain, source=source)
        target = self._funcs if ret else self._sigs
        target[(name, len(params))] = sig
        return sig

    def resolve(self, name: str, arity: int) -> Signature | None:
        """按名字与元数查谓词签名。"""
        return self._sigs.get((name, arity))

    def resolve_func(self, name: str, arity: int) -> Signature | None:
        """按名字与元数查函词签名。"""
        return self._funcs.get((name, arity))

    def resolve_any(self, name: str, arity: int) -> Signature | None:
        return self._sigs.get((name, arity)) or self._funcs.get((name, arity))

    def signatures(self) -> list[Signature]:
        return list(self._sigs.values()) + list(self._funcs.values())

    def predicate_names(self) -> list[str]:
        return sorted({k[0] for k in self._sigs})

    # ------------------------------------------------------------ 编译
    def compile(self, statements: list[A.Statement]) -> CompileReport:
        """把 `class` / `module` / `category` / `action` / `relation` 声明编译进术语库。

        两遍：先登记所有类名与继承关系，再编译成员签名。
        原因：同一文件里 `class Train` 引用其后声明的 `Track` 时，若单遍处理会把
        `Track` 当成未知类型退化为 `Entity`，造成假类型冲突（P2 集成时实测发现）。
        """
        rep = CompileReport()
        self._declare_classes(statements)
        for st in statements:
            self._compile_statement(st, rep, owner=None)
        return rep

    def _declare_classes(self, statements: list[A.Statement]) -> None:
        pairs: list[tuple[str, str | None]] = []

        def walk(items) -> None:
            for s in items:
                if isinstance(s, A.ClassDecl):
                    pairs.append((s.name, s.super_name))
                    walk(s.members)
                elif isinstance(s, (A.ModuleDecl, A.CategoryDecl)):
                    walk(s.body)

        walk(statements)
        for name, _ in pairs:
            self.declare_type(name, "Entity")
        for name, sup in pairs:
            if sup:
                self._types[name] = TypeDef(name, sup if sup in self._types else "Entity")

    def _compile_statement(
        self, st: A.Statement, rep: CompileReport, owner: str | None
    ) -> None:
        if isinstance(st, A.ModuleDecl):
            for inner in st.body:
                self._compile_statement(inner, rep, owner=st.name)
            rep.messages.append(f"模块 {st.name}：{len(st.body)} 条声明")
        elif isinstance(st, A.CategoryDecl):
            for inner in st.body:
                self._compile_statement(inner, rep, owner=f"{owner}.{st.name}" if owner else st.name)
        elif isinstance(st, A.ClassDecl):
            self._compile_class(st, rep)
        elif isinstance(st, A.ActionDecl):
            params = tuple(self._infer_param_types(st.atom))
            self.declare_signature(st.atom.name, params, kind="action", source="action 声明")
            rep.signatures.append(f"action {st.atom.name}/{len(params)}")
        elif isinstance(st, A.Fact) and st.kind == "relation":
            params = tuple(self._infer_param_types(st.atom))
            self.declare_signature(st.atom.name, params, kind="relation", source="relation 声明")
            rep.signatures.append(f"relation {st.atom.name}/{len(params)}")
        elif isinstance(st, A.Fact) and st.kind == "functional":
            # 函数性属性：同一主体同一属性只允许一个取值（0293.4 §8.4 a 冲突检测的前提）
            params = tuple(self._infer_param_types(st.atom))
            kind = "attribute" if st.atom.name.startswith("Has") else "relation"
            self.declare_signature(st.atom.name, params, kind=kind,
                                   domain={"functional": True},
                                   source="functional 声明")
            rep.signatures.append(f"functional {st.atom.name}/{len(params)}")
        elif isinstance(st, A.FunDecl):
            ret = "Number"
            sig = self.declare_signature(
                st.name, tuple(["Entity"] * len(st.params)), kind="attribute", ret=ret,
                source=f"fun 声明（{owner or '-'}）",
            )
            rep.signatures.append(f"fun {sig.name}/{sig.arity} -> {ret}")
        elif isinstance(st, A.Rule):
            self._declare_rule_head(st, rep, owner)

    def _declare_rule_head(self, st: A.Rule, rep: CompileReport, owner: str | None) -> None:
        """规则头本身声明一个派生谓词：首次出现时登记签名。"""
        head = st.head
        if self.resolve(head.name, len(head.args)) is not None:
            return
        params = tuple(self._infer_term_type(a) for a in head.args)
        if head.name.startswith("Is"):
            kind = "category"
        elif head.name.startswith("Has"):
            kind = "attribute"
        else:
            kind = "relation"
        self.declare_signature(head.name, params, kind=kind,
                               source=f"规则结论（{owner or '-'}）")
        rep.signatures.append(f"{head.name}/{len(params)}（规则结论）")

    def _infer_term_type(self, term: A.Term) -> str:
        if isinstance(term, A.Num):
            return "Int" if term.is_int else "Float"
        if isinstance(term, A.Str):
            return "String"
        if isinstance(term, A.Bool):
            return "Bool"
        if isinstance(term, A.ListLit):
            return "List"
        if isinstance(term, A.DictLit):
            return "Dict"
        if isinstance(term, A.Func):
            sig = self.resolve_func(term.name, len(term.args))
            return (sig.ret if sig and sig.ret else "Any")
        return "Entity"

    def _compile_class(self, st: A.ClassDecl, rep: CompileReport) -> None:
        self.declare_type(st.name, st.super_name or "Entity")
        rep.types.append(st.name)

        # 自动生成类别谓词 Is<类名>(entity)（§6.2 d)）
        self.declare_signature(f"Is{st.name}", (st.name,), kind="category",
                               source=f"class {st.name} 自动生成")
        rep.signatures.append(f"Is{st.name}/1")

        for member in st.members:
            if isinstance(member, A.Fact):
                atom = member.atom
                params = tuple(self._infer_param_types(atom))
                kind = "attribute" if atom.name.startswith("Has") else "relation"
                domain = {"functional": True} if member.kind == "functional" else None
                sig = self.declare_signature(atom.name, params, kind=kind, domain=domain,
                                             source=f"class {st.name} 声明")
                rep.signatures.append(f"{sig.name}/{sig.arity}")
                # 属性访问函词：HasX(C, T) → HasX(C) = T（仅在首参显式声明为本类时生成）
                if params and params[0] == st.name:
                    self.declare_signature(atom.name, (st.name,), kind=kind,
                                           ret=params[-1], source=f"class {st.name} 函词")
                    rep.signatures.append(f"{atom.name}/1 -> {params[-1]}")
            elif isinstance(member, A.FunDecl):
                self.declare_signature(member.name, (st.name,), kind="attribute",
                                       ret="Number", source=f"class {st.name} 函词")
            elif isinstance(member, (A.ClassDecl, A.ModuleDecl, A.CategoryDecl)):
                self._compile_statement(member, rep, owner=st.name)
            elif isinstance(member, A.Rule):
                self._declare_rule_head(member, rep, st.name)
            else:
                # 其余（赋值、打印等）不是声明，留给语义检查
                pass

    def _infer_param_types(self, atom: A.Func) -> list[str]:
        """从声明式原子推断参数类型：大写常量视为类型名，其余视为 Entity。"""
        out: list[str] = []
        for arg in atom.args:
            if isinstance(arg, A.Const) and arg.name in self._types:
                out.append(arg.name)
            elif isinstance(arg, A.Const) and arg.name[:1].isupper():
                # 未登记的类型名按实体处理，避免强行拒绝
                out.append("Entity")
            else:
                out.append("Entity")
        return out

    # ------------------------------------------------------------ 展示
    def summary(self) -> dict:
        return {
            "types": len(self._types),
            "classes": [t.name for t in self._types.values() if not t.builtin],
            "predicates": len(self._sigs),
            "functions": len(self._funcs),
        }

    def clone(self) -> "Ontology":
        new = Ontology()
        new._types = dict(self._types)
        new._sigs = dict(self._sigs)
        new._funcs = dict(self._funcs)
        return new

    def with_domain(self, pred: str, arity: int, domain: dict) -> "Ontology":
        """给某个谓词补值域（单位/上下界/枚举），返回新副本，不修改原对象。"""
        new = self.clone()
        key = (pred, arity)
        if key in new._sigs:
            new._sigs[key] = replace(new._sigs[key], domain=domain)
        return new


def from_source(source: str) -> tuple[Ontology, CompileReport]:
    """从 TSRL 源码编译出术语库（类构造、动作、关系声明）。"""
    from .parser import parse  # 局部导入避免循环

    onto = Ontology()
    rep = onto.compile(parse(source))
    return onto, rep


def with_domain(onto: Ontology, pred: str, arity: int, domain: dict) -> Ontology:
    """给某个谓词补值域（如单位、上下界），返回新的术语库副本。"""
    return onto.with_domain(pred, arity, domain)
