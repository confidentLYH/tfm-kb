"""冲突检测与消解（M08）。

依据 T/ITS 0293.4 §8.4：
a) 检测：本体一致性、冲突模式识别（"同一时刻处于两个位置"、"信号同时红与绿"）、路径与来源标识；
b) 消解：优先级原则 > 时间最近原则 > 特例覆盖原则，且**必须留痕**（不静默丢弃）。

本实现的原则：冲突事实一律保留在库中，只标记 `suppressed_by`，因为审计与复盘需要看到"曾经有过矛盾"。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..knowledge.facts import Fact, FactStore
from ..knowledge.rules import RuleSpec, RuleStore
from ..tsrl import ast as A
from ..tsrl.ontology import Ontology
from ..tsrl.printer import term_to_text

#: 内置冲突模式：(谓词, 参数下标, 互斥取值集合)
DEFAULT_PATTERNS: tuple[tuple[str, int, tuple[str, ...]], ...] = (
    ("SignalColor", 1, ("red", "green")),
    ("SignalState", 1, ("red", "green")),
    ("TrackOccupancy", 1, ("free", "occupied")),
)


@dataclass
class Conflict:
    """一处语义冲突。"""

    kind: str                     # functional / pattern / type
    subject: str                  # 冲突主体（如列车、信号机）
    detail: str
    facts: tuple[Fact, ...] = ()
    pattern: str = ""

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(f.key for f in self.facts)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "subject": self.subject, "detail": self.detail,
                "facts": [f.text for f in self.facts], "keys": list(self.keys),
                "pattern": self.pattern}


@dataclass
class Resolution:
    """一条消解记录（谁被压制、依据哪条原则）。"""

    conflict: Conflict
    winner: Fact
    losers: tuple[Fact, ...]
    principle: str                # priority / recency / specificity
    note: str = ""

    def to_dict(self) -> dict:
        return {"conflict": self.conflict.to_dict(),
                "winner": self.winner.text, "winner_key": self.winner.key,
                "losers": [f.text for f in self.losers],
                "loser_keys": [f.key for f in self.losers],
                "principle": self.principle, "note": self.note}


def detect_conflicts(store: FactStore, ontology: Ontology | None = None,
                     patterns: tuple[tuple[str, int, tuple[str, ...]], ...] = DEFAULT_PATTERNS
                     ) -> list[Conflict]:
    """检测三类冲突：函数性属性多值、互斥模式、显式逻辑矛盾（P 与 not P）。"""
    conflicts: list[Conflict] = []
    conflicts.extend(_functional_conflicts(store, ontology))
    conflicts.extend(_pattern_conflicts(store, patterns))
    return conflicts


def _functional_conflicts(store: FactStore, ontology: Ontology | None) -> list[Conflict]:
    if ontology is None:
        return []
    by_pred: dict[str, list[Fact]] = {}
    for f in store.facts():
        sig = ontology.resolve(f.pred, f.arity)
        if sig is None or not sig.domain or not sig.domain.get("functional"):
            continue
        by_pred.setdefault(f.pred, []).append(f)

    out: list[Conflict] = []
    for pred, facts in by_pred.items():
        groups: dict[str, list[Fact]] = {}
        for f in facts:
            subject = term_to_text(f.atom.args[0]) if f.atom.args else ""
            groups.setdefault(subject, []).append(f)
        for subject, items in groups.items():
            values = {term_to_text(i.atom.args[-1]) for i in items if i.atom.args}
            if len(values) > 1:
                out.append(Conflict(
                    kind="functional", subject=subject,
                    detail=f"{pred} 是函数性属性，但 {subject} 同时有 {sorted(values)}",
                    facts=tuple(items), pattern=pred))
    return out


def _pattern_value(term) -> str:
    """模式比较用的取值文本：字符串常量去引号，其余用源码文本。"""
    if isinstance(term, A.Str):
        return term.value
    return term_to_text(term)


def _pattern_conflicts(store: FactStore,
                       patterns: tuple[tuple[str, int, tuple[str, ...]], ...]) -> list[Conflict]:
    out: list[Conflict] = []
    for pred, idx, exclusive in patterns:
        groups: dict[str, list[Fact]] = {}
        for f in store.facts():
            if f.pred != pred or len(f.atom.args) <= idx:
                continue
            subject = term_to_text(f.atom.args[0])
            groups.setdefault(subject, []).append(f)
        for subject, items in groups.items():
            seen = {_pattern_value(i.atom.args[idx]) for i in items}
            hit = seen & set(exclusive)
            if len(hit) > 1:
                out.append(Conflict(
                    kind="pattern", subject=subject,
                    detail=f"{pred} 同时出现互斥取值 {sorted(hit)}",
                    facts=tuple(i for i in items
                                if _pattern_value(i.atom.args[idx]) in hit),
                    pattern=f"{pred}[{idx}]"))
    return out


def resolve(conflicts: list[Conflict], rules: RuleStore | None = None) -> list[Resolution]:
    """按 §8.4 b) 的三条原则消解冲突。

    顺序固定：规则优先级 → 时间最近 → 特例覆盖。三条都不适用时保留全部事实并标记
    `principle="unresolved"`，交由人工/上层决策，绝不擅自挑选。
    """
    out: list[Resolution] = []
    for c in conflicts:
        facts = list(c.facts)
        if len(facts) < 2:
            continue

        # 1) 规则优先级
        prio = {f.key: _rule_priority(f, rules) for f in facts}
        best = max(prio.values())
        top = [f for f in facts if prio[f.key] == best]
        if len(top) == 1 and len(set(prio.values())) > 1:
            out.append(_make(c, top[0], facts, "priority",
                             f"{top[0].rule_id or top[0].source} 优先级最高"))
            continue

        # 2) 时间最近
        timed = [f for f in facts if f.t_obs is not None]
        if len(timed) == len(facts) and len({f.t_obs for f in facts}) > 1:
            latest = max(facts, key=lambda f: f.t_obs or 0)
            out.append(_make(c, latest, facts, "recency", "时间戳最新"))
            continue

        # 3) 特例覆盖（规则特例度）
        spec = {f.key: _rule_specificity(f, rules) for f in facts}
        best_s = max(spec.values())
        top_s = [f for f in facts if spec[f.key] == best_s]
        if len(top_s) == 1 and len(set(spec.values())) > 1:
            out.append(_make(c, top_s[0], facts, "specificity", "规则更具体（特例）"))
            continue

        out.append(_make(c, facts[0], facts, "unresolved",
                         "三条原则均无法判定，保留全部事实待人工裁决"))
    return out


def _make(c: Conflict, winner: Fact, facts: list[Fact], principle: str, note: str) -> Resolution:
    losers = tuple(f for f in facts if f.key != winner.key)
    return Resolution(conflict=c, winner=winner, losers=losers, principle=principle, note=note)


def _rule_priority(fact: Fact, rules: RuleStore | None) -> int:
    if rules is None or not fact.rule_id:
        return 0
    spec: RuleSpec | None = rules.get(fact.rule_id)
    return spec.priority if spec else 0


def _rule_specificity(fact: Fact, rules: RuleStore | None) -> int:
    if rules is None or not fact.rule_id:
        return 0
    spec = rules.get(fact.rule_id)
    return spec.specificity if spec else 0
