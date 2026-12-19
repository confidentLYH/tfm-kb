"""溯源与解释（M09）：证据链、为什么成立、为什么不成立。

对应 T/ITS 0293.4 §8.4 c)：每次推理生成规则轨迹与证据链，列出支撑数据项、来源及时间戳。
"""

from __future__ import annotations

from ..knowledge.facts import FactStore
from ..knowledge.rules import RuleSpec, RuleStore
from ..reasoning.engine import _body_goals, solve
from ..tsrl import ast as A
from ..tsrl.printer import term_to_text


def why(store: FactStore, atom: A.Func | str, *, max_depth: int = 6) -> dict:
    """构造某条结论的证据树。

    返回结构：
    ```
    {"atom": "...", "found": True,
     "candidates": [ {"key","kind","source","t_obs","rule_id","confidence",
                      "premises":[ 子节点 ... ]} ]}
    ```
    叶子节点（观测事实）没有 premises，其 `source` 即原始证据来源。
    """
    text = atom if isinstance(atom, str) else term_to_text(atom)
    node: dict = {"atom": text, "found": False, "candidates": []}
    facts = [f for f in store.facts() if f.text == text]
    if not facts:
        return node
    node["found"] = True
    for f in sorted(facts, key=lambda x: (x.kind != "derived", x.key)):
        node["candidates"].append(_fact_node(store, f, max_depth, frozenset()))
    return node


def _fact_node(store: FactStore, fact, depth: int, seen: frozenset[str]) -> dict:
    out: dict = {
        "key": fact.key,
        "kind": fact.kind,
        "source": fact.source,
        "t_obs": fact.t_obs,
        "t_recv": fact.t_recv,
        "confidence": fact.confidence,
        "rule_id": fact.rule_id,
        "premises": [],
    }
    if depth <= 0 or fact.key in seen:
        return out
    seen = seen | {fact.key}
    for key in fact.premises:
        pre = store.get(key)
        if pre is None:
            out["premises"].append({"key": key, "missing": True})
        else:
            out["premises"].append(_fact_node(store, pre, depth - 1, seen))
    return out


def why_not(store: FactStore, rules: RuleStore, goal: A.Func) -> dict:
    """说明某个目标为何不成立：逐规则、逐前提列出阻塞点。"""
    text = term_to_text(goal)
    direct = store.match(goal)
    if direct:
        return {"goal": text, "satisfied": True, "via": "facts",
                "facts": [f.key for f, _ in direct]}
    attempts = []
    for spec in rules.candidates(goal.name):
        attempts.append(_rule_blockers(store, spec, goal))
    return {"goal": text, "satisfied": False, "via": "none", "attempts": attempts}


def _rule_blockers(store: FactStore, spec: RuleSpec, goal: A.Func) -> dict:
    """逐前提求解，**按顺序累积绑定**，定位第一个阻塞点。

    必须先把目标与规则头合一，否则会得出"该规则能成立"的误导结论——
    目标里的约束（如轨道编号）并没有进入体的求解（P2 集成时实测踩到）。
    按顺序累积同样必须：`s > lim` 只有在前面已绑定 s、lim 时才有意义。
    """
    from ..reasoning.unify import unify

    binding = unify(goal, spec.head, {})
    if binding is None:
        return {"rule_id": spec.rule_id, "name": spec.name, "priority": spec.priority,
                "applicable": False, "blockers": [], "failed_at": "规则头与目标不匹配"}

    goals = _body_goals(spec.body)
    blockers = []
    failed_at = None
    for i, g in enumerate(goals):
        first = None
        try:
            for b, _used in solve(g, store, binding):
                first = b
                break
        except Exception:              # 求值失败也算"无法满足"
            first = None
        ok = first is not None
        blockers.append({"index": i, "goal": term_to_text(g), "satisfied": ok})
        if not ok:
            failed_at = term_to_text(g)
            break
        binding = first
    return {
        "rule_id": spec.rule_id,
        "name": spec.name,
        "priority": spec.priority,
        "applicable": failed_at is None and len(blockers) == len(goals),
        "blockers": blockers,
        "failed_at": failed_at,
    }
