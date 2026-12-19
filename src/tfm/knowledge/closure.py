"""限速来源封闭（N27 / D-35）：把"查全了"这件事变成一条可审计的**事实**。

为什么需要它：N26 之后限速分成位置级 `SectionSpeedLimit` 与列车级 `Limit` 两类。
两类并存时，"慢车不超速"这类结论从 `REFUTED` 退化成 `UNKNOWN`——因为 `Limit(T1, …)`
没记录，开放世界假设下"没记录 ≠ 不存在"。要恢复可反证，就必须显式声明"该位置的限速
来源已经查全"，而不是在代码里默认它查全了。

设计要点：

1. **声明是数据，不是代码**。`LimitsClosed(Section_BC)` 是库里的一个事实，谁提供数据谁负责声明。
2. **作用域是位置**。封闭性只对"该区段"，不能因为某区段查全就认为所有区段都查全。
3. **不猜**。没有声明就返回空集，宁可答 `UNKNOWN`，不许默认封闭。
4. **主体要对得上**。给了 `train` 就必须确认它当前占用该区段，否则封闭性对这次判定无意义。

用法：

    from tfm.knowledge.closure import closed_predicates
    c = closed_predicates(store, section="Section_BC", train="T1")
    gate = Gate(store, rules, ontology, closed=c.closed if c.ok else None)
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .facts import FactStore

#: 声明"该位置的限速来源已查全"的谓词名。属**判定控制谓词**，不是轨交领域本体谓词，
#: 故不进 N11 对齐台账（口径见 `docs/N27_DESIGN.md` §6）。
CLOSURE_PRED = "LimitsClosed"

#: 闭合一个位置时，默认随之视为"已查全"的谓词。只放限速这一类——
#: 占用、状态、结论谓词的封闭性语义完全不同，不该被顺手带上。
DEFAULT_CLOSED = ("Limit",)


@dataclass(frozen=True)
class Closure:
    """一次封闭声明的解析结果。`ok=False` 时 `closed` 必为空集，且 `reason` 说明原因。"""

    ok: bool
    closed: frozenset[str] = frozenset()
    section: str | None = None
    train: str | None = None
    reason: str = ""
    facts: tuple[str, ...] = field(default=(), compare=False)

    def as_kwargs(self) -> dict:
        """直接喂给 `Gate(closed=...)`；未声明时返回空 dict（＝不启用封闭）。"""
        return {"closed": set(self.closed)} if self.ok else {}


def _atoms(store: FactStore, pred: str) -> list[tuple[str, ...]]:
    out: list[tuple[str, ...]] = []
    for f in store.facts():
        if f.pred == pred:
            out.append(tuple(_arg_text(a) for a in f.atom.args))
    return out


def _arg_text(arg) -> str:
    from ..tsrl.printer import term_to_text

    return term_to_text(arg)


def closed_predicates(store: FactStore, *, section: str,
                      train: str | None = None,
                      preds: tuple[str, ...] = DEFAULT_CLOSED) -> Closure:
    """读库里的 `LimitsClosed(位置)` 声明，产出可传给守门器的封闭谓词集合。

    - 没有声明 → `ok=False`、空集（不猜）；
    - 声明了但 `train` 未占用该区段 → `ok=False`（封闭性对这次判定无意义）；
    - 声明了且主体对得上 → `ok=True`，`closed` 为 `preds`。
    """
    declared = {a[0] for a in _atoms(store, CLOSURE_PRED) if a}
    if section not in declared:
        return Closure(ok=False, section=section, train=train,
                       reason=f"未声明 {CLOSURE_PRED}({section})：限速来源是否查全未知")

    if train is not None:
        # 占用两种形态都要认：D-21 拆出的 `Occupies/2`（时点态）与 `Occupancy/4`（区间态）。
        # 只认前者的话，N29 按时段配速时"该车此刻就在这一段"会被判成"未占用"，
        # 封闭声明就白声明了。
        occupied = {(a[0], a[1]) for a in _atoms(store, "Occupies") if len(a) >= 2}
        occupied |= {(a[0], a[1]) for a in _atoms(store, "Occupancy") if len(a) >= 2}
        if (train, section) not in occupied:
            return Closure(ok=False, section=section, train=train,
                           reason=f"{train} 未占用 {section}：该封闭声明不适用于本次判定")

    facts = (f"{CLOSURE_PRED}({section})"
             + (f" + Occupies({train}, {section})" if train else ""),)
    return Closure(ok=True, closed=frozenset(preds), section=section, train=train,
                   reason=f"已声明 {CLOSURE_PRED}({section})，"
                          f"{'、'.join(preds)} 视为已查全",
                   facts=facts)
