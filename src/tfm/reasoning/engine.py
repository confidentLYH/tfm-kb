"""推理引擎（M07）：前向链接与反向链接。

对应 T/ITS 0293.4：
- §8.3.1 a) 前向链接：新事实入库 → 触发规则 → 结论入库 → 链式触发；
- §8.3.1 b) 反向链接：目标入栈 → 找结论匹配的规则 → 前提变子目标 → 递归；
- §8.3.2 十步流程：绑定表、动态表（本实现以 `used` 事实键序列记录中间证据）、执行栈（递归）、回溯。

确定性：规则按 `(-priority, -specificity, rule_id)` 排序，事实按入库顺序，保证同样输入产生同样输出。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..knowledge.facts import Fact, FactStore
from ..knowledge.rules import RuleSpec, RuleStore
from ..tsrl import ast as A
from ..tsrl.printer import term_to_text
from .unify import substitute, unify, walk

MAX_DEPTH = 200


class EvaluationError(Exception):
    """表达式无法求值（含未绑定变量、类型不匹配、除零等）。"""


# ---------------------------------------------------------------- 表达式求值

def evaluate(term: A.Term, binding: dict) -> object:
    """求值算术/比较表达式。返回 Python 值（int/float/str/bool）。"""
    term = walk(term, binding)
    if isinstance(term, A.Num):
        return term.value
    if isinstance(term, A.Str):
        return term.value
    if isinstance(term, A.Bool):
        return term.value
    if isinstance(term, A.Const):
        return term.name
    if isinstance(term, A.Var):
        raise EvaluationError(f"变量 {term.name} 未绑定，无法求值")
    if isinstance(term, A.Unary):
        v = evaluate(term.operand, binding)
        if not isinstance(v, (int, float)):
            raise EvaluationError(f"一元 {term.op} 需要数值，实际 {v!r}")
        return -v if term.op == "-" else v
    if isinstance(term, A.Binary):
        op = term.op
        if op in ("+", "-", "*", "/", "//", "%", "**"):
            left = evaluate(term.left, binding)
            right = evaluate(term.right, binding)
            if not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
                raise EvaluationError(f"算术 {op} 需要数值，实际 {left!r} 与 {right!r}")
            if op == "+":
                return left + right
            if op == "-":
                return left - right
            if op == "*":
                return left * right
            if op == "/":
                if right == 0:
                    raise EvaluationError("除零")
                return left / right
            if op == "//":
                if right == 0:
                    raise EvaluationError("整除除零")
                return left // right
            if op == "%":
                if right == 0:
                    raise EvaluationError("取模除零")
                return left % right
            return left ** right
        if op in ("==", "!=", ">", "<", ">=", "<="):
            left = evaluate(term.left, binding)
            right = evaluate(term.right, binding)
            return _compare(op, left, right)
        if op == "and":
            return bool(evaluate(term.left, binding)) and bool(evaluate(term.right, binding))
        if op == "or":
            return bool(evaluate(term.left, binding)) or bool(evaluate(term.right, binding))
        raise EvaluationError(f"不支持的运算符 {op}")
    if isinstance(term, A.Not):
        return not bool(evaluate(term.operand, binding))
    if isinstance(term, A.Logical):
        vals = [bool(evaluate(i, binding)) for i in term.items]
        return all(vals) if term.op == "and" else any(vals)
    raise EvaluationError(f"术语 {term_to_text(term)} 无法求值（函词求值属 P5 数学层）")


def _compare(op: str, left: object, right: object) -> bool:
    if op == "==":
        return left == right
    if op == "!=":
        return left != right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return {">": left > right, "<": left < right,
                ">=": left >= right, "<=": left <= right}[op]
    if op in (">", "<", ">=", "<=") and isinstance(left, str) and isinstance(right, str):
        return {">": left > right, "<": left < right,
                ">=": left >= right, "<=": left <= right}[op]
    raise EvaluationError(f"比较 {op} 的类型不兼容：{left!r} 与 {right!r}")


# ---------------------------------------------------------------- 求解（对事实库）

def solve(goal: A.Term, store: FactStore, binding: dict | None = None,
          depth: int = 0, restrict: frozenset[str] | None = None):
    """把目标在**事实库**中求解，逐次产出 `(binding, used_keys)`。

    只做前向推理的内部求解：不递归规则（规则递归由 `prove` 负责）。

    `restrict` 给定时，只接受键在集合内的事实——半朴素求值用它限定"本轮新增"
    （§8.3.1 a 的增量版本：不重复扫描上一轮已经算过的组合）。
    """
    if binding is None:
        binding = {}
    if depth > MAX_DEPTH:
        raise EvaluationError("求解深度超限")

    if isinstance(goal, A.Func):
        pattern = substitute(goal, binding)
        if not isinstance(pattern, A.Func):
            return
        for fact, sub in store.match(pattern):
            if restrict is not None and fact.key not in restrict:
                continue
            merged = dict(binding)
            merged.update(sub)
            yield merged, (fact.key,)
        return

    if isinstance(goal, A.Logical):
        if goal.op == "and":
            yield from _solve_and(goal.items, store, binding, (), depth)
        else:
            for item in goal.items:
                yield from solve(item, store, binding, depth + 1)
        return

    if isinstance(goal, A.Not):
        for _ in solve(goal.operand, store, binding, depth + 1):
            return          # 有解则否定失败（否定即失败，决策 D-18）
        yield binding, ()
        return

    if isinstance(goal, A.Quant):
        if goal.kind == "exists":
            for b, used in solve(goal.body, store, binding, depth + 1):
                yield b, used
            return
        # forall：不存在反例
        for _ in solve(goal.body, store, binding, depth + 1):
            return
        yield binding, ()
        return

    if isinstance(goal, A.Binary):
        try:
            ok = bool(evaluate(goal, binding))
        except EvaluationError:
            return
        if ok:
            yield binding, ()
        return

    if isinstance(goal, A.Bool):
        if goal.value:
            yield binding, ()
        return


def _solve_and(goals, store: FactStore, binding: dict, used: tuple[str, ...], depth: int,
               restrictions: tuple[frozenset[str] | None, ...] | None = None):
    """按顺序求解合取；`restrictions[i]` 限定第 i 个目标只看某些事实键（半朴素变体）。"""
    if not goals:
        yield binding, used
        return
    first, rest = goals[0], goals[1:]
    r0 = None if restrictions is None else restrictions[0]
    rrest = None if restrictions is None else restrictions[1:]
    for b, keys in solve(first, store, binding, depth + 1, restrict=r0):
        yield from _solve_and(rest, store, b, used + keys, depth + 1, rrest)



# ---------------------------------------------------------------- 前向链接

@dataclass
class ForwardResult:
    """前向闭包结果。"""

    added: list[Fact] = field(default_factory=list)
    iterations: int = 0
    saturated: bool = False

    @property
    def added_count(self) -> int:
        return len(self.added)

    def derived_atoms(self) -> list[A.Func]:
        return [f.atom for f in self.added]


def _body_goals(body: A.Term) -> tuple[A.Term, ...]:
    if isinstance(body, A.Logical) and body.op == "and":
        return body.items
    return (body,)


def _variants(goals: tuple[A.Term, ...], delta: frozenset[str] | None):
    """半朴素变体：把"第 i 个原子只看本轮新增事实"逐个轮一遍。

    只对谓词原子生效；不带 delta（首轮或非半朴素模式）时只有一个全量变体。
    `delta` 为 `None` 表示"全量"，返回 `(goals, None)`。
    """
    if delta is None:
        return [(goals, None)]
    positions = [i for i, g in enumerate(goals) if isinstance(g, A.Func)]
    if not positions:                       # 体里没有谓词原子（纯比较），只能用全量
        return [(goals, None)]
    return [(goals, pos) for pos in positions]


def _restrictions(n: int, pos: int | None, delta: frozenset[str] | None):
    if pos is None:
        return None
    return tuple(delta if i == pos else None for i in range(n))


def forward_chain(store: FactStore, rules: RuleStore, *, t: float = 0.0,
                  max_iter: int = 64, semi_naive: bool = True,
                  delta: frozenset[str] | None = None) -> ForwardResult:
    """前向链接到不动点（§8.3.1 a）。

    - 只新增**由已入库事实与规则必然成立**的结论（`kind="derived"`）；
    - 不删除、不覆盖既有事实；冲突交给 `tfm.validation` 判定；
    - 达到 `max_iter` 仍未收敛时返回 `saturated=False`，不谎报"推理完成"。

    求值策略：
    - `semi_naive=True`（默认）走半朴素求值：首轮全量，之后每轮只让"体中的一个原子"
      匹配上一轮新增的事实，其余原子照常查全库。对同一实例，只要它的推导用到过某个
      新事实，就一定会被某个原子变体覆盖，因此不丢结论；重复组合由 `store.has` 去重。
    - `delta` 可由调用方显式给出（增量场景：只掌握了少量新事实时），此时首轮即为增量轮。
    """
    result = ForwardResult()
    if len(rules) == 0:
        result.saturated = True
        return result

    ordered = rules.ordered()
    current = delta if delta is not None else (frozenset(store.keys()) if semi_naive else None)

    for it in range(1, max_iter + 1):
        produced: list[Fact] = []
        new_keys: set[str] = set()
        for spec in ordered:
            goals = _body_goals(spec.body)
            for variant_goals, pos in _variants(goals, current):
                restrictions = _restrictions(len(variant_goals), pos, current)
                for binding, used in _solve_and(variant_goals, store, {}, (), 0, restrictions):
                    head = substitute(spec.head, binding)
                    if not isinstance(head, A.Func) or not A.is_ground(head):
                        continue
                    if store.has(head):
                        continue
                    fact = Fact(atom=head, source=f"rule:{spec.rule_id}", kind="derived",
                                t_recv=t, rule_id=spec.rule_id, premises=used)
                    got = store.add(fact)
                    new_keys.add(got)
                    produced.append(store.get(got))
        result.added.extend(produced)
        result.iterations = it
        if not produced:
            result.saturated = True
            break
        current = frozenset(new_keys) if semi_naive else None
    return result


# ---------------------------------------------------------------- 反向链接

@dataclass
class ProofResult:
    """反向证明结果。"""

    success: bool
    binding: dict = field(default_factory=dict)
    steps: list[dict] = field(default_factory=list)
    goal_text: str = ""
    reason: str = ""


def prove(store: FactStore, rules: RuleStore, goal: A.Func, *,
          binding: dict | None = None, max_depth: int = MAX_DEPTH,
          trail: frozenset[str] = frozenset(),
          budget=None) -> ProofResult:
    """反向链接证明（§8.3.1 b、§8.3.2 十步）。

    实现要点：
    - 先查事实（等价于"已入库的直接证据"），再找结论匹配的规则；
    - `trail` 记录当前证明路径上的谓词，阻断左递归（即 A 依赖 A 的循环）；
    - 失败时返回 `reason`，说明卡在哪一步（对应 §8.4 c 可解释性）；
    - `budget` 为可选的步数/墙钟预算（N2 守门器用），默认 `None` 表示不限，
      因此 P2 时代的调用行为完全不变。
    """
    if binding is None:
        binding = {}
    if budget is not None:
        budget.tick()
    for b, used in solve(goal, store, binding):
        # 记录**实例化后的**目标（`HasTrainSpeed(PassengerTrain1, 160)`），而不是带变量的模式，
        # 否则证据链里出现 `HasTrainSpeed(t, v)` 会让人误以为库里存的是模式。
        return ProofResult(True, b, [{"kind": "fact", "goal": term_to_text(substitute(goal, b)),
                                      "facts": list(used)}], term_to_text(goal))
    if isinstance(goal, A.Func) and goal.name in trail:
        return ProofResult(False, {}, [], term_to_text(goal), "检测到规则循环依赖，已阻断")
    if max_depth <= 0:
        return ProofResult(False, {}, [], term_to_text(goal), "证明深度超限")

    candidates = rules.candidates(goal.name) if isinstance(goal, A.Func) else []
    for spec in candidates:
        b = unify(goal, spec.head, dict(binding))
        if b is None:
            continue
        goals = _body_goals(spec.body)
        sub = _prove_all(goals, store, rules, b, max_depth - 1,
                         trail | {spec.head.name}, budget)
        if sub is not None:
            steps = [{"kind": "rule", "rule_id": spec.rule_id, "name": spec.name,
                      "goal": term_to_text(goal)}]
            steps.extend(sub.steps)
            return ProofResult(True, sub.binding, steps, term_to_text(goal))
    return ProofResult(False, {}, [], term_to_text(goal),
                       "事实库与规则库均无法证明该目标")


def _prove_all(goals, store: FactStore, rules: RuleStore, binding: dict,
               max_depth: int, trail: frozenset[str], budget=None) -> ProofResult | None:
    if not goals:
        return ProofResult(True, binding, [])
    first, rest = goals[0], goals[1:]
    if isinstance(first, A.Binary):
        try:
            if not bool(evaluate(first, binding)):
                return None
        except EvaluationError:
            return None
        return _prove_all(rest, store, rules, binding, max_depth, trail, budget)
    if isinstance(first, A.Not):
        inner = prove(store, rules, first.operand, binding=binding,
                      max_depth=max_depth, trail=trail, budget=budget)
        if inner.success:
            return None
        return _prove_all(rest, store, rules, binding, max_depth, trail, budget)
    if isinstance(first, A.Logical):
        for b, used in solve(first, store, binding):
            sub = _prove_all(rest, store, rules, b, max_depth, trail, budget)
            if sub is not None:
                sub.steps.insert(0, {"kind": "fact", "goal": term_to_text(substitute(first, b)),
                                     "facts": list(used)})
                return sub
        return None
    res = prove(store, rules, first, binding=binding, max_depth=max_depth, trail=trail,
                budget=budget) \
        if isinstance(first, A.Func) else None
    if res is None or not res.success:
        return None
    sub = _prove_all(rest, store, rules, res.binding, max_depth, trail, budget)
    if sub is None:
        return None
    sub.steps = res.steps + sub.steps
    return sub
