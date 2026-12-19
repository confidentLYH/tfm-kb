"""规则库（M06）：规则入库校验、优先级排序与候选检索。

对应 T/ITS 0293.4 §7.1 表1（五要素）、§7.3（编写要求）、§7.4 表2（八类规则）。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..tsrl import ast as A
from ..tsrl.errors import Diagnostic
from ..tsrl.printer import term_to_text

#: §7.4 表2 的八类规则：中文名 → 内部标识
RULE_CATEGORIES: dict[str, str] = {
    "状态识别": "state",
    "行为触发": "behavior",
    "优先级推理": "priority",
    "语义关系扩展": "semantic",
    "时序推理": "temporal",
    "空间逻辑": "spatial",
    "协同推理": "cooperative",
    "异常检测": "anomaly",
}
_CATEGORY_IDS = set(RULE_CATEGORIES.values())


@dataclass(frozen=True)
class RuleSpec:
    """一条可执行规则。

    `specificity`（特例度）= 体中的原子数，用于 §8.4 b) 的"特例覆盖原则"：
    体越长、条件越具体的规则优先。
    """

    rule_id: str
    name: str
    head: A.Func
    body: A.Term
    priority: int = 0
    category: str = "state"
    specificity: int = 0
    source_ref: str = ""

    @property
    def text(self) -> str:
        return f"{term_to_text(self.head)} :- {term_to_text(self.body)}"

    def __str__(self) -> str:  # pragma: no cover - 展示用
        return f"[{self.rule_id}] {self.name or ''} {self.text} (p={self.priority})"

    @staticmethod
    def from_ast(rule: A.Rule, *, index: int = 0, source_ref: str = "") -> "RuleSpec":
        if not isinstance(rule, A.Rule):
            raise TypeError(f"需要 Rule 节点，实际为 {type(rule).__name__}")
        cat = rule.category
        if cat in RULE_CATEGORIES:
            cat = RULE_CATEGORIES[cat]
        rule_id = rule.rule_id or f"R{index}"
        return RuleSpec(
            rule_id=rule_id,
            name=rule.rule_name,
            head=rule.head,
            body=rule.body,
            priority=rule.priority,
            category=cat or "state",
            specificity=_count_atoms(rule.body),
            source_ref=source_ref,
        )


def _count_atoms(term: A.Term) -> int:
    """特例度：体中的约束个数（谓词原子与比较式各计 1）。"""
    if isinstance(term, A.Func):
        return 1
    if isinstance(term, A.Logical):
        return sum(_count_atoms(i) for i in term.items)
    if isinstance(term, A.Not):
        return _count_atoms(term.operand)
    if isinstance(term, A.Binary):
        return 1
    return 0


class RuleStore:
    """规则集合。入库即校验，违规规则**拒收**并给出诊断（§7.3 a 机器可执行）。"""

    def __init__(self) -> None:
        self._rules: dict[str, RuleSpec] = {}
        self._by_head: dict[str, list[str]] = {}

    def __len__(self) -> int:
        return len(self._rules)

    def __iter__(self):
        return iter(self.ordered())

    def get(self, rule_id: str) -> RuleSpec | None:
        return self._rules.get(rule_id)

    def rules(self) -> list[RuleSpec]:
        return list(self._rules.values())

    # ------------------------------------------------------------ 写入
    def add(self, spec: RuleSpec) -> list[Diagnostic]:
        diags = validate_rule(spec)
        if any(d.level == "error" for d in diags):
            return diags
        if spec.rule_id in self._rules:
            diags.append(Diagnostic(
                level="error", code="R1101",
                message=f"RuleID 重复：{spec.rule_id}（§7.1 要求全局唯一）", stage="rule"))
            return diags
        self._rules[spec.rule_id] = spec
        self._by_head.setdefault(spec.head.name, []).append(spec.rule_id)
        return diags

    def extend(self, specs) -> list[Diagnostic]:
        out: list[Diagnostic] = []
        for s in specs:
            out.extend(self.add(s))
        return out

    @classmethod
    def from_statements(cls, statements, *, source_ref: str = "") -> tuple["RuleStore", list[Diagnostic]]:
        """从语句列表建规则库，下钻 `module`/`category`/`class` 体（N2 修）。

        修之前只扫顶层：写在 `module {}` 里的规则一条都进不来，而 `compile_source`
        仍报 `ok=True`——"编译通过但规则数为 0"是最难查的一类错。
        """
        store = cls()
        diags: list[Diagnostic] = []
        n = 0
        for st in A.iter_statements(statements, include_class_members=True):
            if isinstance(st, A.Rule):
                n += 1
                ref = source_ref or f"line:{getattr(st, 'line', 0)}"
                diags.extend(store.add(RuleSpec.from_ast(st, index=n, source_ref=ref)))
        return store, diags

    # ------------------------------------------------------------ 读取
    def candidates(self, head_name: str) -> list[RuleSpec]:
        """反向链接用：结论谓词匹配的规则，按优先级与特例度排序。"""
        ids = self._by_head.get(head_name, [])
        specs = [self._rules[i] for i in ids]
        return sorted(specs, key=lambda s: (-s.priority, -s.specificity, s.rule_id))

    def ordered(self) -> list[RuleSpec]:
        """前向链接的确定性顺序（§7.1 Priority + §8.4 特例覆盖）。"""
        return sorted(self._rules.values(), key=lambda s: (-s.priority, -s.specificity, s.rule_id))


def validate_rule(spec: RuleSpec) -> list[Diagnostic]:
    """静态校验：RuleID 非空、头为原子、变量安全、分类合法。"""
    diags: list[Diagnostic] = []
    if not spec.rule_id or not spec.rule_id.strip():
        diags.append(Diagnostic(level="error", code="R1102",
                                message="规则缺少 RuleID（§7.1 要求全局唯一标识）", stage="rule"))
    if not isinstance(spec.head, A.Func):
        diags.append(Diagnostic(level="error", code="R1200",
                                message="规则结论必须是单个谓词原子", stage="rule"))
        return diags

    head_vars = A.free_vars(spec.head)
    positive = _positive_vars(spec.body)
    neg_vars = _negative_vars(spec.body)
    for v in sorted(head_vars - positive):
        diags.append(Diagnostic(level="error", code="R1201",
                                message=f"规则头变量 {v} 未在规则体中正向绑定", stage="rule"))
    for v in sorted(neg_vars - positive):
        diags.append(Diagnostic(level="error", code="R1202",
                                message=f"否定前提中的变量 {v} 未在正向部分绑定（变量不安全）",
                                stage="rule"))
    if spec.category and spec.category not in _CATEGORY_IDS:
        diags.append(Diagnostic(level="warning", code="R2101",
                                message=f"未知规则分类 {spec.category}（§7.4 表2 共八类）",
                                stage="rule"))
    return diags


def _positive_vars(term: A.Term) -> set[str]:
    from ..tsrl.semantics import Checker  # 复用 P1 的口径，避免两套实现
    return Checker._positive_vars(term)  # type: ignore[attr-defined]


def _negative_vars(term: A.Term) -> set[str]:
    from ..tsrl.semantics import Checker
    return Checker._negative_vars(term)  # type: ignore[attr-defined]
