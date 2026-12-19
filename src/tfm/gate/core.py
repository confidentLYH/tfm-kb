"""六态守门器（N2 / K4）：判定顺序即规范。

判定顺序 D0→D7（见 `docs/N2_DESIGN.md` §3），先命中先返回：

    D0 形状 → D1 签名 → D2 视图 → D3 冲突 → D4 证明 → D5 函数式反驳 → D6 否定(对偶) → D7 归因

两条最容易写错的地方：

1. **D3 必须在 D4 之前**。若先证明，两个互斥来源里"先入库的那个"会被证成，
   等于静默择一——这正是 B4-02 要抓的错误。
2. **D5 不是"证不出来就算假"**。只有当谓词被声明为函数式（主体→唯一值），
   且视图内确有另一取值时，才允许判 `REFUTED`。非函数式谓词一律 `UNKNOWN`。
"""

from __future__ import annotations

import time

from ..knowledge.facts import FactStore
from ..knowledge.project import project_occupancy
from ..knowledge.view import View, knowledge_view
from ..knowledge.rules import RuleStore
from ..reasoning.engine import _body_goals, _solve_and, prove
from ..reasoning.unify import unify
from ..tsrl import ast as A
from ..tsrl.ontology import Ontology
from ..tsrl.printer import term_to_text
from .budget import Budget, BudgetExceeded, Meter
from .verdict import Decision, Finding, Verdict


def goal_of(text: str) -> A.Term:
    """把裸命题文本解析成 AST。

    TSRL 顶层事实必须是 `fact P(...);`（D-13），所以这里补壳再解析——
    这只是**调用约定**的适配，不改语言。
    """
    from ..tsrl import parse

    src = text.strip()
    if src.lower().startswith("not "):
        return A.Not(goal_of(src[4:]))
    if not src.endswith(";"):
        src += ";"
    if not src.lower().startswith("fact "):
        src = "fact " + src
    stmts = parse(src)
    if len(stmts) != 1 or not isinstance(stmts[0], A.Fact):
        raise ValueError(f"不是单个谓词原子：{text!r}")
    return stmts[0].atom


def _text(term: A.Term) -> str:
    return term_to_text(term)


def _same_val(a: object, b: object) -> bool:
    """取值相等：数值按数值比（Int/Float 放宽，D-08），其余按文本。"""
    if isinstance(a, A.Num) and isinstance(b, A.Num):
        return float(a.value) == float(b.value)
    return _text(a) == _text(b)


def _pred_of(text: str) -> str | None:
    m = _PRED_RE.match(text or "")
    return m.group(1) if m else None


class Gate:
    """六态守门器。

    `agent` 参数在 N2 中**接收但不使用**：主体知识要等 N3 把 `agent`/`t_valid`/`t_known`
    加入 `Fact` 才有意义。此处保留形参是为了让调用方和后续模块共用同一签名。
    """

    def __init__(self, store: FactStore, rules: RuleStore,
                 ontology: Ontology | None = None, *,
                 budget: Budget | None = None,
                 functional: set[str] | None = None,
                 project: bool = True,
                 closed: set[str] | None = None) -> None:
        self.store = store
        self.rules = rules
        self.ontology = ontology or Ontology()
        self.budget = budget or Budget()
        #: 显式指定的函数式谓词；None 表示从本体签名的 `domain["functional"]` 读
        self._functional = set(functional) if functional is not None else None
        #: N27（D-35）：声明"来源已查全"的谓词集合。默认空集＝纯开放世界，
        #: 与 N26 及以前的行为逐位一致。非空时，仅当某谓词**在该视图里一条匹配事实都没有**
        #: 且不是"库里有、视图里被裁掉"的情形，才把它当作"不存在"用于否证。
        self._closed = frozenset(closed) if closed else frozenset()
        #: N15：是否在给了 `as_of` 时把占用窗投影成时点态。默认开；关掉用于对照实验。
        self._project = project
        #: 最近一次判定的投影明细（`None` 表示这次没用投影），供审计与报告读取
        self.last_projection = None

    # ------------------------------------------------------------ 对外
    def decide(self, goal: A.Term | str, *, as_of: float | None = None,
               agent: str | None = None) -> Decision:
        if isinstance(goal, str):
            goal = goal_of(goal)
        meter = Meter(self.budget)
        t0 = time.perf_counter()
        try:
            decision = self._decide(goal, as_of, agent, meter)
        except BudgetExceeded as exc:
            decision = Decision(
                Verdict.TIMEOUT, _text(goal),
                (Finding("timeout", str(exc), {"kind": exc.kind, "limit": exc.limit,
                                               "steps": exc.steps}),),
                reason="判定超出预算，按超时处理（不记为不成立）",
            )
        decision.elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)
        return decision

    # ------------------------------------------------------------ 判定主体
    def _decide(self, goal: A.Term, as_of: float | None, agent: str | None,
                meter: Meter) -> Decision:
        text = _text(goal)

        # D0 命题形状
        if isinstance(goal, A.Not):
            inner = goal.operand
            if not isinstance(inner, A.Func):
                return Decision(Verdict.NOT_APPLICABLE, text,
                                (Finding("syntax", "否定只能作用于单个谓词原子"),))
            sub = self._decide(inner, as_of, agent, meter)
            flip = {Verdict.ENTAILED: Verdict.REFUTED, Verdict.REFUTED: Verdict.ENTAILED}
            if sub.verdict in flip:
                return Decision(flip[sub.verdict], text, sub.findings,
                                reason=f"否定对偶翻转（内层 {sub.verdict.value}）",
                                steps=sub.steps)
            return Decision(sub.verdict, text, sub.findings,
                            reason=sub.reason, steps=sub.steps)
        if not isinstance(goal, A.Func):
            return Decision(Verdict.NOT_APPLICABLE, text,
                            (Finding("syntax", f"命题必须是谓词原子，实际为 {type(goal).__name__}"),))
        if not A.is_ground(goal):
            return Decision(Verdict.NOT_APPLICABLE, text,
                            (Finding("syntax", "命题含未绑定变量，不是可判定的封闭命题"),))

        # D1 签名
        n = len(goal.args)
        if self.ontology.resolve(goal.name, n) is None:
            known = goal.name in set(self.ontology.predicate_names())
            msg = (f"谓词 {goal.name}/{n} 的元数与本体不符"
                   if known else f"谓词 {goal.name}/{n} 未在本体登记")
            return Decision(Verdict.NOT_APPLICABLE, text, (Finding("signature", msg),),
                            reason="命题超出本系统可表达的语义范围")

        # D2 知识视图 K_agent(as_of)
        view = self._view(as_of, agent)

        # D3 冲突（必须先于证明）
        if self._is_functional(goal.name, n):
            values = self._values(view.store, goal)
            if len(values) >= 2:
                return Decision(
                    Verdict.CONFLICT, text,
                    (Finding("evidence", f"同一主体有 {len(values)} 个互斥取值，且无权排序",
                             {"values": [_text(v) for v in values]}),),
                    reason="知识自相矛盾，不得静默择一",
                )

        # D4 证明
        proof = prove(view.store, self.rules, goal, budget=meter)
        if proof.success:
            used = tuple(k for s in proof.steps for k in s.get("facts", ()))
            return Decision(Verdict.ENTAILED, text, (), reason="可证成立",
                            steps=proof.steps, used=used)

        # D5 函数式反驳
        if n >= 2 and self._is_functional(goal.name, n):
            alts = [v for v in self._values(view.store, goal)
                    if not _same_val(v, goal.args[-1])]
            if alts:
                return Decision(
                    Verdict.REFUTED, text,
                    (Finding("numeric", f"函数式谓词已知取值为 {[_text(v) for v in alts]}",
                             {"alternatives": [_text(v) for v in alts]}),),
                    reason="与已知唯一取值冲突，按语义闭包判为不成立",
                )

        # D7 规则级判定：全确定否证 → REFUTED；否则归因 UNKNOWN
        return self._classify(view, goal)

    # ------------------------------------------------------------ 视图与取值
    def _view(self, as_of: float | None, agent: str | None = None) -> View:
        """`K_agent(as_of)`：主体、获知时刻、有效期三重裁剪（N3）。

        N15：给了 `as_of` 就先把 4 元占用窗投影成 2 元时点态（`Occupies`），
        再进视图——规则语言没有区间算术，投影是"当前时刻"唯一的绑定方式。
        没给 `as_of` 就不投影：不设默认时刻，默认值最容易把"不知道"装成"知道"。
        """
        store = self.store
        proj = None
        if as_of is not None and self._project:
            proj = project_occupancy(store, as_of)
            store = proj.store
        self.last_projection = proj
        return knowledge_view(store, agent=agent, as_of=as_of)

    def _is_functional(self, pred: str, arity: int) -> bool:
        if self._functional is not None:
            return pred in self._functional
        sig = self.ontology.resolve(pred, arity)
        domain = (sig.domain or {}) if sig is not None else {}
        return bool(domain.get("functional"))

    def _values(self, view: FactStore, goal: A.Func) -> list[A.Term]:
        """函数式谓词：同主体（除末位参数外全部相同）已记录的各取值。"""
        key = tuple(_text(a) for a in goal.args[:-1])
        out: list[A.Term] = []
        for f in view.facts():
            if f.pred != goal.name or len(f.atom.args) != len(goal.args):
                continue
            if tuple(_text(a) for a in f.atom.args[:-1]) != key:
                continue
            val = f.atom.args[-1]
            if not any(_same_val(val, seen) for seen in out):
                out.append(val)
        return out

    # ------------------------------------------------------------ 规则级判定
    def _classify(self, view: View, goal: A.Func) -> Decision:
        """规则不许或规则也推不出时，按候选规则逐条定性。

        三种情形：

        1. 某条规则的体在数据上**可满足**却没推出目标 → 引擎与判定不一致，报 `UNKNOWN(rule)`；
        2. 每条规则的体都不可满足，但**去掉比较/否定后**可满足
           → 比较条件被数据全面否证 → `REFUTED(rule)`；
        3. 至少一条规则去掉比较后仍不可满足 → 谓词原子匹配不上 → 缺证据/未获知。

        为什么不复用 `explain.why_not`：它每个前提只取**第一个**解，而"否证"必须排除
        **所有**解。用它会把"118 是碰到的第一个速度"当成"118 是唯一速度"，进而假报不成立。
        """
        text = _text(goal)
        pairs = []
        for spec in self.rules.candidates(goal.name):
            b = unify(goal, spec.head, {})
            if b is not None:
                pairs.append((spec, b))

        if not pairs:
            n_all = sum(1 for f in self.store.facts() if f.pred == goal.name)
            n_view = sum(1 for f in view.store.facts() if f.pred == goal.name)
            if n_all == 0:
                return Decision(Verdict.UNKNOWN, text,
                                (Finding("rule", f"谓词 {goal.name} 无可用规则，库中亦无该谓词事实",
                                         {"pred": goal.name}),),
                                reason="无规则覆盖")
            if n_view == 0:
                # 视图裁掉了它：原因可能是越权，也可能是未获知/过期
                code = view.reason_for(goal.name) or "time"
                notes = view.notes_for(goal.name)
                msg = notes[0] if notes else f"{goal.name} 有 {n_all} 条事实，但在 as_of 视图中不可见"
                return Decision(Verdict.UNKNOWN, text,
                                (Finding(code, msg,
                                         {"pred": goal.name, "facts_total": n_all,
                                          "facts_visible": 0}),),
                                reason="当前主体不可见" if code == "permission" else "尚未获知")
            return Decision(Verdict.UNKNOWN, text,
                            (Finding("evidence", f"谓词 {goal.name} 有事实，但均不满足目标",
                                     {"pred": goal.name}),),
                            reason="事实不匹配")

        determinate: list[str] = []
        closed_used: list[str] = []
        missing: list[tuple] = []
        for spec, binding in pairs:
            goals = _body_goals(spec.body)
            if self._satisfiable(goals, view.store, binding):
                return Decision(Verdict.UNKNOWN, text,
                                (Finding("rule", f"规则 {spec.rule_id} 前提可满足却未推出目标，"
                                                 "引擎与判定不一致", {"rule_id": spec.rule_id}),),
                                reason="内部不一致")
            present = [g for g in goals if isinstance(g, A.Func)]
            if self._satisfiable(present, view.store, binding):
                determinate.append(spec.rule_id)
                continue
            # N27（D-35）：前提匹配不上，先问一句"是不是封闭谓词缺的事实"。
            # 只有**每一条**缺口前提都能被封闭假设解释，才把这条规则当作"否证"；
            # 只要还有一条非封闭缺口，就仍是"缺证据"——封闭不许掩盖真缺口。
            absent = [g for g in present
                      if not self._satisfiable([g], view.store, binding)]
            if absent and all(self._closed_absent(g, view, binding) for g in absent):
                determinate.append(spec.rule_id)
                closed_used.extend(g.name for g in absent)
                continue
            missing.append((spec, present, binding))

        if not missing:
            detail = {"rules": determinate}
            note = ""
            if closed_used:
                names = sorted(set(closed_used))
                detail["closed"] = names
                note = f"；其中 {len(closed_used)} 条前提按封闭假设（{'、'.join(names)}）视为不存在"
            return Decision(Verdict.REFUTED, text,
                            (Finding("rule",
                                     f"{len(determinate)} 条候选规则的前提在数据上均成立、"
                                     f"比较条件均不成立，判定为不成立{note}",
                                     detail),),
                            reason="所有规则路径被数据否证"
                                   + ("（含封闭假设）" if closed_used else ""))

        code, msg, detail = self._missing_cause(missing[0], view)
        return Decision(Verdict.UNKNOWN, text, (Finding(code, msg, detail),), reason=msg)

    @staticmethod
    def _satisfiable(goals, view: FactStore, binding: dict) -> bool:
        try:
            for _ in _solve_and(list(goals), view, dict(binding), (), 0):
                return True
        except Exception:          # 求值失败（类型不匹配、除零）也算不可满足
            return False
        return False

    def _closed_absent(self, goal: A.Func, view: View, binding: dict) -> bool:
        """该前提能否按封闭假设当作"不存在"。

        三个条件缺一不可：

        1. 谓词被调用方显式声明封闭（`Gate(closed=...)`）；
        2. 在**当前视图**里确实没有匹配事实（否则不是"不存在"，而是"不满足"，另有分支处理）；
        3. 该谓词不是"库里有、视图里被裁掉"——那是无权/未获知，绝不许当成"不存在"。

        第 3 条是这层最容易被写错的地方：把"看不见"当"没有"，就等于用越权或过期数据
        给出确定性结论，比答"不知道"危险得多。
        """
        if goal.name not in self._closed:
            return False
        if self._satisfiable([goal], view.store, binding):
            return False
        n_all = sum(1 for f in self.store.facts() if f.pred == goal.name)
        n_view = sum(1 for f in view.store.facts() if f.pred == goal.name)
        if n_all > 0 and n_view == 0:
            return False           # 被视图裁掉：未获知/无权，不是"不存在"
        return True

    def _missing_cause(self, item, view: View) -> tuple[str, str, dict]:
        spec, goals, _binding = item
        for g in goals:
            if not isinstance(g, A.Func):
                continue
            pred = g.name
            n_all = sum(1 for f in self.store.facts() if f.pred == pred)
            n_view = sum(1 for f in view.store.facts() if f.pred == pred)
            if n_view == 0:
                # 视图裁掉了它：原因可能是越权，也可能是未获知/过期——不能一律记成"缺证据"
                code = "evidence" if n_all == 0 else (view.reason_for(pred) or "time")
                if n_all == 0:
                    msg = f"缺少必要观测：{pred} 在库中无任何事实（规则 {spec.rule_id}）"
                else:
                    notes = view.notes_for(pred)
                    msg = notes[0] if notes else f"{pred} 在 as_of 视图中不可见"
                return code, msg, {"rule_id": spec.rule_id, "pred": pred,
                                   "facts_total": n_all, "facts_visible": n_view,
                                   "hidden_reason": code}
        pred0 = goals[0].name if goals and isinstance(goals[0], A.Func) else "?"
        return ("evidence",
                f"{pred0} 有事实，但没有任何组合满足规则 {spec.rule_id} 的前提",
                {"rule_id": spec.rule_id, "pred": pred0})
