"""增量更新与真值维护（§8.5）。

对应 T/ITS 0293.4 §8.5「增量更新」：新事实到达时不必重算全库；事实被撤回时，
**依赖它的结论必须一起失效**，否则库里会留下"前提已不存在却仍宣称成立"的孤儿结论。

三个动作：
- `assert_facts`：增量断言。只把新事实当作 delta 驱动求值，不重扫已算过的组合。
- `retract`：撤回 + 级联失效 + **重推**。多支撑结论（同时被两条规则支持）在撤掉
  其中一条依据后仍应成立，所以删完必须重推，不能一删了之。
- `closure_equals_full`：自检工具，验证增量结果与全量重算一致（测试用）。

设计取舍（写清楚，避免以后被误读）：
- 失效判定是**谓词级**而非实例级：撤回 `HasTrainSpeed(T1,160)` 会清掉所有
  `SpeedWarning` 派生事实再重推。原因是我们只保存了每条派生事实的**一条**证据链
  （`premises`），无法据此判断"这条结论是否还有别的支撑"；重推是最小正确解。
- 因此本题的"增量"收益在**断言侧**（只算新增触发），撤回侧是一次局部闭包。
  实例级真值维护（记录全部支撑、按依赖图精确失效）留到 P2.5-B，接口不变。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..knowledge.facts import Fact, FactStore
from ..knowledge.rules import RuleSpec, RuleStore
from ..tsrl import ast as A
from .engine import forward_chain


@dataclass
class DeltaResult:
    """一次增量更新的结果。"""

    added: list[Fact] = field(default_factory=list)     # 本次新增（或重推恢复）的事实
    removed: list[str] = field(default_factory=list)    # 被撤回的事实键（含级联）
    iterations: int = 0
    saturated: bool = True

    @property
    def changed(self) -> bool:
        return bool(self.added or self.removed)

    def to_dict(self) -> dict:
        return {"added": [f.text for f in self.added], "removed": list(self.removed),
                "iterations": self.iterations, "saturated": self.saturated}


def _body_predicates(term: A.Term) -> set[str]:
    """规则体引用到的谓词名（含否定与析取内部）。"""
    out: set[str] = set()

    def walk(t: A.Term) -> None:
        if isinstance(t, A.Func):
            out.add(t.name)
        elif isinstance(t, A.Logical):
            for item in t.items:
                walk(item)
        elif isinstance(t, A.Not):
            walk(t.operand)
        elif isinstance(t, A.Quant):
            walk(t.body)

    walk(term)
    return out


def affected_predicates(rules: RuleStore, seeds: set[str]) -> set[str]:
    """从 `seeds` 出发，求"结论会受其影响"的谓词集合（反向依赖闭包）。"""
    dep: dict[str, set[str]] = {}
    for spec in rules.rules():
        dep.setdefault(spec.head.name, set()).update(_body_predicates(spec.body))

    affected: set[str] = set()
    frontier = set(seeds)
    while frontier:
        nxt: set[str] = set()
        for head, preds in dep.items():
            if head in affected:
                continue
            if preds & frontier:
                affected.add(head)
                nxt.add(head)
        frontier = nxt
    return affected


class IncrementalEngine:
    """把"事实库 + 规则库"包成一个可增量更新的知识视图。"""

    def __init__(self, store: FactStore, rules: RuleStore, *, t: float = 0.0) -> None:
        self.store = store
        self.rules = rules
        self.t = t

    # ------------------------------------------------------------ 断言
    def assert_facts(self, facts) -> DeltaResult:
        """增量断言：只以新事实为 delta 求值，不重扫已有组合。"""
        keys: list[str] = []
        for f in facts:
            keys.append(self.store.add(f if isinstance(f, Fact) else Fact.from_ast(f)))
        if not keys or len(self.rules) == 0:
            return DeltaResult(iterations=0, saturated=True)
        res = forward_chain(self.store, self.rules, t=self.t, delta=frozenset(keys))
        return DeltaResult(added=res.added, iterations=res.iterations, saturated=res.saturated)

    def assert_source(self, statements, *, source: str = "sensor") -> DeltaResult:
        """从编译产物批量断言（自动跳过声明类语句）。"""
        facts = [Fact.from_ast(st.atom, source=source)
                 for st in statements
                 if isinstance(st, A.Fact) and st.kind not in
                 {"relation", "action", "fun", "functional"}]
        return self.assert_facts(facts)

    # ------------------------------------------------------------ 撤回
    def retract(self, key: str) -> DeltaResult:
        """撤回一条事实：级联失效 + 对受影响谓词重推。

        返回的 `removed` 是"确实不再成立"的键；`added` 是因仍有其他支撑而恢复的结论。
        """
        fact = self.store.get(key)
        if fact is None:
            return DeltaResult(iterations=0, saturated=True)

        affected = affected_predicates(self.rules, {fact.pred})
        # 1) 受影响派生事实全部失效（不区分是谁推的：证据链只留了一条，无法判定）
        doomed = [f.key for f in self.store.facts()
                  if f.kind == "derived" and f.pred in affected]
        removed: set[str] = set()
        for k in [key, *doomed]:
            if k in self.store:
                removed.update(self.store.retract_cascade(k))

        # 2) 对受影响谓词重推：仍能被剩余事实支撑的结论会自己回来
        specs = [s for s in self.rules.rules() if s.head.name in affected]
        if not specs:
            return DeltaResult(removed=sorted(removed, key=_key_order),
                               iterations=0, saturated=True)
        sub = RuleStore()
        sub.extend(specs)
        res = forward_chain(self.store, sub, t=self.t)
        recovered = {f.key for f in res.added}
        removed -= recovered                       # 恢复了的不算"失效"
        return DeltaResult(added=res.added,
                           removed=sorted(removed, key=_key_order),
                           iterations=res.iterations, saturated=res.saturated)

    def retract_source(self, source: str) -> DeltaResult:
        """按来源整批撤回（传感器断线、整帧数据作废等场景）。"""
        keys = [f.key for f in self.store.facts() if f.source == source]
        merged = DeltaResult()
        for k in keys:
            r = self.retract(k)
            merged.removed.extend(r.removed)
            merged.added.extend(r.added)
            merged.iterations = max(merged.iterations, r.iterations)
        merged.removed = sorted(set(merged.removed), key=_key_order)
        return merged

    # ------------------------------------------------------------ 自检
    def closure_equals_full(self) -> bool:
        """当前库与"从零全量重算"是否一致（用于测试与回归，不做运行时开销）。"""
        fresh = FactStore()
        for f in self.store.facts():
            if f.kind != "derived":
                fresh.add(Fact(atom=f.atom, source=f.source, kind=f.kind,
                               t_obs=f.t_obs, t_recv=f.t_recv,
                               confidence=f.confidence, evidence=f.evidence))
        forward_chain(fresh, self.rules, t=self.t)
        return {f.text for f in fresh.facts()} == {f.text for f in self.store.facts()}


def _key_order(k: str) -> int:
    return int(k[1:]) if k[:1] == "f" and k[1:].isdigit() else 0
