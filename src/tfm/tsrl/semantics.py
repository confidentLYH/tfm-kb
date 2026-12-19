"""TSRL 静态语义检查（类型 / 签名 / 值域 / 变量安全）。

检查项与诊断码：
- T1101 未登记的谓词；
- T1102 未登记的函词；
- T1103 谓词被当成项使用（或反之）；
- T1104 公式位置出现算术表达式；
- T1105 公式位置出现非公式项；
- T1201 参数类型不符；
- T1202 元数不符（由查表失败体现，单独给出提示）；
- T1203 值域越界；
- T1301 同一变量被要求为两个不兼容类型；
- T1302 规则头变量未在体中绑定；
- T1303 否定式中的变量未在正向部分出现（变量安全）；
- T1304 赋值目标必须是变量或函词；
- W2101 `let` 调用的谓词未声明为动作；
- W2102 知识库操作的原子含变量（非地面项）；
- W2103 `select` 查询的谓词未在本体登记（可能来自动态库）。

本模块只报告，不修改 AST；`CheckResult.ok` 为真表示无 error。
"""

from __future__ import annotations

from . import ast as A
from .errors import CheckResult, Diagnostic
from .ontology import Ontology

_NUMERIC = ("Number", "Int", "Float")


class _Derived:
    """规则头派生谓词的临时签名：只有参数表，无值域。"""

    __slots__ = ("params", "domain")

    def __init__(self, params: tuple[str, ...]) -> None:
        self.params = params
        self.domain = None


class Checker:
    def __init__(self, onto: Ontology) -> None:
        self.onto = onto
        self.diags: list[Diagnostic] = []
        self.bindings: dict[str, str] = {}
        #: 规则头引入的派生谓词：(名字, 元数) → 参数类型（静态阶段一律 Any）
        self.declared_heads: dict[tuple[str, int], tuple[str, ...]] = {}

    # ------------------------------------------------------------ 入口
    def check(self, statements: list[A.Statement]) -> CheckResult:
        self._collect_heads(statements)
        for st in statements:
            self.bindings = {}
            self._statement(st)
        return CheckResult(statements=statements, diagnostics=self.diags)

    def _collect_heads(self, statements: list[A.Statement]) -> None:
        """先登记所有规则头，避免"同文件内先用后声明"被误报为未登记谓词。

        类型一律取 Any：派生谓词的参数类型要由 P2 的规则语义确定，
        P1 只负责保证结构合法，不猜测类型。
        """
        for st in statements:
            if isinstance(st, A.Rule):
                self.declared_heads.setdefault(
                    (st.head.name, len(st.head.args)), ("Any",) * len(st.head.args)
                )
            elif isinstance(st, A.ClassDecl):
                self._collect_heads(st.members)
            elif isinstance(st, (A.ModuleDecl, A.CategoryDecl)):
                self._collect_heads(st.body)

    def _err(self, code: str, msg: str, st: A.Statement, level: str = "error") -> None:
        self.diags.append(
            Diagnostic(level=level, code=code, message=msg, line=getattr(st, "line", 0),
                       col=getattr(st, "col", 0), stage="type")
        )

    # ------------------------------------------------------------ 语句
    def _statement(self, st: A.Statement) -> None:
        if isinstance(st, A.Fact):
            self._atom(st.atom, st)
        elif isinstance(st, A.Rule):
            # 先检查体、后检查头：体里的谓词参数携带更具体的类型，
            # 否则"体要求 Train、头推断为 Entity"会误报类型冲突。
            self._formula(st.body, st)
            self._atom(st.head, st)
            positive = self._positive_vars(st.body)
            for v in sorted(A.free_vars(st.head) - positive):
                self._err("T1302", f"规则头变量 {v} 未在规则体中绑定", st)
            neg = self._negative_vars(st.body)
            for v in sorted(neg - positive):
                self._err("T1303", f"否定式中的变量 {v} 未在正向部分出现（变量不安全）", st)
        elif isinstance(st, (A.Ask, A.Tell)):
            for g in st.goals:
                self._formula(g, st)
        elif isinstance(st, A.Let):
            for call in st.calls:
                sig = self.onto.resolve(call.name, len(call.args))
                if sig is None:
                    # 动作词表由管理方提供，P1 未接入领域动作库，按宽松模式警告而非拒绝
                    self._err("W2101", f"{call.name}/{len(call.args)} 未登记为动作，按宽松模式接受",
                              st, level="warning")
                    for arg in call.args:
                        self._value(arg, None, st)
                else:
                    if sig.kind != "action":
                        self._err("W2101", f"{call.name} 未声明为动作（kind={sig.kind}）", st,
                                  level="warning")
                    self._check_args(call, sig, st)
        elif isinstance(st, A.Assign):
            ok_target = isinstance(st.target, (A.Var, A.Func)) or (
                st.mode == "is" and isinstance(st.target, A.Const)
            )
            if not ok_target:
                self._err("T1304", "赋值目标必须是变量或函词（`is` 允许实体常量作同址目标）", st)
            self._value(st.expr, None, st)
        elif isinstance(st, A.KbOp):
            self._atom(st.atom, st)
            if not A.is_ground(st.atom):
                self._err("W2102", f"{st.mode} 的参数不是地面项（含变量）", st, level="warning")
        elif isinstance(st, A.Select):
            if self.onto.predicate_names() and st.pred not in self.onto.predicate_names():
                self._err("W2103", f"select 查询的谓词 {st.pred} 未在本体登记", st,
                          level="warning")
        elif isinstance(st, A.Print):
            self._value(st.expr, None, st)
        elif isinstance(st, A.ActionDecl):
            self._atom(st.atom, st)
        elif isinstance(st, (A.ClassDecl, A.ModuleDecl, A.CategoryDecl)):
            body = st.members if isinstance(st, A.ClassDecl) else st.body
            for inner in body:
                if isinstance(inner, A.Fact):
                    # 类体内的属性/关系是"声明"，已由术语库编译，不当作事实校验
                    continue
                if isinstance(inner, A.FunDecl):
                    self._value(inner.expr, "Number", inner)
                    continue
                self.bindings = {}
                self._statement(inner)

    # ------------------------------------------------------------ 原子与参数
    def _atom(self, atom: A.Func, st: A.Statement) -> None:
        sig = self.onto.resolve(atom.name, len(atom.args))
        if sig is None:
            derived = self.declared_heads.get((atom.name, len(atom.args)))
            if derived is not None:
                # 规则头引入的派生谓词：结构合法，参数类型留待推理阶段
                self._check_args(atom, _Derived(derived), st)
                return
            other = self.onto.resolve_func(atom.name, len(atom.args))
            same_name = [s for s in self.onto.signatures() if s.name == atom.name]
            if other is not None:
                self._err("T1103", f"{atom.name} 是函词（返回 {other.ret}），不能作为公式使用", st)
            elif same_name:
                arities = ", ".join(str(s.arity) for s in same_name)
                self._err("T1202", f"谓词 {atom.name} 的元数不符：已登记元数为 {arities}，"
                                   f"此处为 {len(atom.args)}", st)
            else:
                self._err("T1101", f"未登记的谓词 {atom.name}/{len(atom.args)}", st)
            for a in atom.args:
                self._value(a, None, st)
            return
        self._check_args(atom, sig, st)

    def _check_args(self, call: A.Func, sig, st: A.Statement) -> None:
        for i, (arg, ptype) in enumerate(zip(call.args, sig.params)):
            domain = sig.domain if ptype in _NUMERIC else None
            self._value(arg, ptype, st, domain=domain, pos=i)

    # ------------------------------------------------------------ 公式
    def _formula(self, t: A.Term, st: A.Statement) -> None:
        if isinstance(t, A.Func):
            self._atom(t, st)
        elif isinstance(t, A.Logical):
            if t.op == "or":
                self._formula_or(t, st)
            else:
                for i in t.items:
                    self._formula(i, st)
        elif isinstance(t, A.Not):
            self._formula(t.operand, st)
        elif isinstance(t, A.Quant):
            prev = self.bindings.get(t.var)
            self.bindings[t.var] = "Entity"
            self._formula(t.body, st)
            if prev is None:
                self.bindings.pop(t.var, None)
            else:
                self.bindings[t.var] = prev
        elif isinstance(t, A.Binary):
            if t.op in (">", "<", ">=", "<=", "==", "!="):
                self._value(t.left, "Number", st)
                self._value(t.right, "Number", st)
            else:
                self._err("T1104", f"公式位置出现算术运算 '{t.op}'（缺少比较或谓词）", st)
        else:
            self._err("T1105", f"公式位置出现非公式项：{t}", st)

    def _formula_or(self, t: A.Logical, st: A.Statement) -> None:
        """析取分支各自在独立绑定环境下检查，再按"公共父类型"合并变量类型。

        例：`IsTrain(v) or IsCar(v)` 中 v 的分支约束分别是 Train/Car，
        它不是类型冲突，而是取并集（Vehicle）。若两个分支来自无关的类（无公共父类），
        则退化为 Any 并给出 T1301，因为该变量不可能同时满足两者。
        """
        outer = dict(self.bindings)
        seen: dict[str, list[str]] = {}
        for item in t.items:
            self.bindings = dict(outer)
            self._formula(item, st)
            for name, typ in self.bindings.items():
                if name not in outer:
                    seen.setdefault(name, []).append(typ)
        self.bindings = outer
        for name, types in seen.items():
            if name == "_":
                continue
            self.bindings[name] = self._lub(types, name, st)

    def _lub(self, types: list[str], var: str, st: A.Statement) -> str:
        """最小公共父类型；不存在（除 Any）时报告 T1301 并取 Any。"""
        uniq = [t for t in dict.fromkeys(types)]
        if len(uniq) == 1:
            return uniq[0]
        if any(t in ("Any", "Nil") for t in uniq):
            return "Any"
        cand = uniq[0]
        while cand != "Any":
            if all(self.onto.is_subtype(t, cand) for t in uniq):
                return cand
            td = self.onto.type_of(cand)
            if td is None or td.super_name is None:
                break
            cand = td.super_name
        self._err("T1301", f"变量 {var} 在各析取分支中的类型无公共父类：{uniq}", st)
        return "Any"

    # ------------------------------------------------------------ 项
    def _value(self, term: A.Term, expected: str | None, st: A.Statement,
               domain: dict | None = None, pos: int = 0) -> str:
        if isinstance(term, A.Var):
            if term.name == "_":
                return "Any"
            cur = self.bindings.get(term.name)
            if cur is None:
                self.bindings[term.name] = expected or "Any"
                return expected or "Any"
            if expected and not self._compatible(cur, expected) and cur != "Any":
                self._err("T1301",
                          f"变量 {term.name} 已被用作 {cur}，此处要求 {expected}", st)
                return cur
            if cur == "Any":
                self.bindings[term.name] = expected or "Any"
            return self.bindings[term.name]

        if isinstance(term, A.Num):
            actual = "Int" if term.is_int else "Float"
            if expected and not self._compatible(actual, expected):
                self._err("T1201", f"参数 {pos} 类型不符：期望 {expected}，实际 {actual}", st)
            self._check_domain(term, domain, st, pos)
            return actual

        if isinstance(term, A.Str):
            if expected and not self._compatible("String", expected):
                self._err("T1201", f"参数 {pos} 类型不符：期望 {expected}，实际 String", st)
            return "String"

        if isinstance(term, A.Bool):
            if expected and not self._compatible("Bool", expected):
                self._err("T1201", f"参数 {pos} 类型不符：期望 {expected}，实际 Bool", st)
            return "Bool"

        if isinstance(term, A.Nil):
            return "Nil"

        if isinstance(term, A.Const):
            if (term.name in self.onto.predicate_names()
                    and not self.onto.has_type(term.name)
                    and self.onto.resolve_func(term.name, 0) is None):
                self._err("T1103", f"{term.name} 是谓词，不能作为项使用", st)
                return "Any"
            # 常量的类属在静态阶段未知（由事实/接地给出），只能检查"是否允许实体"
            if expected and not self._is_entity_like(expected):
                self._err("T1201",
                          f"参数 {pos} 类型不符：期望 {expected}，实际为实体常量 {term.name}", st)
            return "Entity"

        if isinstance(term, A.Func):
            sig = self.onto.resolve_func(term.name, len(term.args))
            if sig is not None:
                self._check_args(term, sig, st)
                ret = sig.ret or "Any"
                if expected and not self._compatible(ret, expected):
                    self._err("T1201", f"参数 {pos} 类型不符：期望 {expected}，函词返回 {ret}", st)
                return ret
            other = self.onto.resolve(term.name, len(term.args))
            if other is not None:
                self._err("T1103", f"{term.name} 是谓词，不能作为项使用", st)
                return "Any"
            self._err("T1102", f"未登记的函词 {term.name}/{len(term.args)}", st)
            for a in term.args:
                self._value(a, None, st)
            return "Any"

        if isinstance(term, A.Unary):
            self._value(term.operand, "Number", st)
            return "Number"

        if isinstance(term, A.Binary):
            self._value(term.left, "Number", st)
            self._value(term.right, "Number", st)
            if expected and not self._compatible("Number", expected):
                self._err("T1201", f"参数 {pos} 类型不符：期望 {expected}，算术结果为 Number", st)
            return "Number"

        if isinstance(term, A.ListLit):
            for item in term.items:
                self._value(item, None, st)
            if expected and not self._compatible("List", expected):
                self._err("T1201", f"参数 {pos} 类型不符：期望 {expected}，实际 List", st)
            return "List"

        if isinstance(term, A.DictLit):
            for k, v in term.pairs:
                self._value(k, None, st)
                self._value(v, None, st)
            if expected and not self._compatible("Dict", expected):
                self._err("T1201", f"参数 {pos} 类型不符：期望 {expected}，实际 Dict", st)
            return "Dict"

        if isinstance(term, A.Index):
            self._value(term.target, None, st)
            self._value(term.key, None, st)
            return "Any"

        if isinstance(term, (A.Logical, A.Not, A.Quant)):
            self._err("T1105", f"公式不能出现在项位置：{term}", st)
            return "Any"

        return "Any"

    def _check_domain(self, num: A.Num, domain: dict | None, st: A.Statement, pos: int) -> None:
        if not domain:
            return
        value = num.value
        lo = domain.get("min")
        hi = domain.get("max")
        unit = domain.get("unit", "")
        if lo is not None and value < lo:
            self._err("T1203", f"参数 {pos} 取值 {num} 低于下界 {lo}{unit}", st)
        if hi is not None and value > hi:
            self._err("T1203", f"参数 {pos} 取值 {num} 高于上界 {hi}{unit}", st)
        enum = domain.get("enum")
        if enum is not None and value not in enum:
            self._err("T1203", f"参数 {pos} 取值 {num} 不在允许集合 {enum} 内", st)

    def _compatible(self, actual: str, expected: str) -> bool:
        if expected in ("Any", None) or actual in ("Any", "Nil"):
            return True
        # 数值放宽：Int 可赋给 Float（不丢精度），反之不允许
        if actual == "Int" and expected == "Float":
            return True
        return self.onto.is_subtype(actual, expected)

    def _is_entity_like(self, type_name: str) -> bool:
        """该类型是否接受一个"实体常量"（Entity 及其子类）。"""
        return type_name in ("Entity", "Any", "Class") or self.onto.is_subtype(type_name, "Entity")

    # ------------------------------------------------------------ 变量安全
    @staticmethod
    def _positive_vars(t: A.Term) -> set[str]:
        if isinstance(t, A.Func):
            return A.free_vars(t)
        if isinstance(t, A.Logical):
            out: set[str] = set()
            for i in t.items:
                out |= Checker._positive_vars(i)
            return out
        if isinstance(t, A.Not):
            return set()
        if isinstance(t, A.Quant):
            return set()
        return A.free_vars(t)

    @staticmethod
    def _negative_vars(t: A.Term) -> set[str]:
        if isinstance(t, A.Not):
            return A.free_vars(t.operand)
        if isinstance(t, A.Logical):
            out: set[str] = set()
            for i in t.items:
                out |= Checker._negative_vars(i)
            return out
        if isinstance(t, A.Quant):
            return set()
        return set()


def check(statements: list[A.Statement], onto: Ontology) -> CheckResult:
    """对语句列表做静态语义检查。"""
    return Checker(onto).check(statements)
