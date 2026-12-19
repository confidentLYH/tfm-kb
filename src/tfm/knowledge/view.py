"""知识视图 `K_a(t, τ)`：在 (主体, 判定时刻) 下，**谁**在**何时**能看到**哪条**事实。

这是 N3 的核心。它存在的理由很朴素：一条事实"为真"和"被某个主体知道"是两件事。
把两者混为一谈，系统就会拿后台记录去回答一线人员的问题——这是交通领域最危险的一类错误。

三条裁剪规则（顺序即优先级）：

1. **主体**：`fact.agent` 非空且不等于查询主体 → 越权，隐藏，原因 `permission`；
2. **获知时刻**：`known_at > as_of` → 尚未获知，隐藏，原因 `time`；
3. **有效期**：`t_valid = [lo, hi)` 不含 `as_of` → 该时段本就不成立，隐藏，原因 `time`。

被隐藏事实的派生结论一并撤出（`retract_cascade`），因为"结论为真"的理由是"前提可见"。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .facts import Fact, FactStore


@dataclass(frozen=True)
class View:
    """一次判定的知识视图。`hidden` 记录每个被隐藏事实的原因，供归因使用。"""

    store: FactStore
    #: 事实键 → (原因码, 谓词, 说明)
    hidden: dict[str, tuple[str, str, str]] = field(default_factory=dict)
    as_of: float | None = None
    agent: str | None = None

    def reason_for(self, pred: str) -> str | None:
        """该谓词下是否存在被隐藏的事实；返回最需要报告的原因码。"""
        codes = {code for code, p, _ in self.hidden.values() if p == pred}
        if not codes:
            return None
        # 越权优先于未获知：观众更需要知道"你没权限"，而不是"你还没收到"
        return "permission" if "permission" in codes else "time"

    def notes_for(self, pred: str) -> list[str]:
        return [msg for _code, p, msg in self.hidden.values() if p == pred]

    @property
    def hidden_count(self) -> int:
        return len(self.hidden)


def _hide_reason(fact: Fact, agent: str | None, as_of: float | None) -> tuple[str, str] | None:
    if fact.agent is not None and fact.agent != agent:
        return ("permission", f"{fact.text} 属于主体 {fact.agent}，当前主体 {agent or '（未指定）'} 不可见")
    if as_of is None:
        return None
    if fact.known_at > as_of:
        return ("time", f"{fact.text} 于 {fact.known_at} 才获知，判定时刻 {as_of} 尚未获知")
    if fact.t_valid is not None:
        lo, hi = fact.t_valid
        if not (lo <= as_of < hi):
            return ("time", f"{fact.text} 的有效区间 [{lo}, {hi}) 不含判定时刻 {as_of}")
    if fact.t_obs is not None and fact.t_obs > as_of:
        return ("time", f"{fact.text} 的观测时刻 {fact.t_obs} 晚于判定时刻 {as_of}")
    return None


def knowledge_view(store: FactStore, *, agent: str | None = None,
                   as_of: float | None = None) -> View:
    """构造 `K_agent(as_of)`：只保留该主体在该时刻**可知且成立**的事实。"""
    snap = store.snapshot()
    pred_of = {f.key: f.pred for f in snap.facts()}
    hidden: dict[str, tuple[str, str, str]] = {}

    doomed: list[tuple[str, str]] = []
    for f in snap.facts():
        hit = _hide_reason(f, agent, as_of)
        if hit is not None:
            hidden[f.key] = (hit[0], f.pred, hit[1])
            doomed.append((f.key, hit[0]))

    for key, code in doomed:
        if key not in snap:
            continue
        removed = snap.retract_cascade(key)
        for k in removed:
            if k not in hidden:
                hidden[k] = (code, pred_of.get(k, ""), f"前提不可见，派生结论一并撤出（{code}）")

    return View(store=snap, hidden=hidden, as_of=as_of, agent=agent)
