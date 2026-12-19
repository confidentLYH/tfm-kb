"""时点投影：把 4 元占用窗投影成 2 元时点态事实（N15 / D-23）。

**为什么需要这一层**：`Occupancy(Train, Section, From, To)` 是区间事实，而规则语言里
没有任何区间算术——`Occupies(Train, Track)` 才是规则头能匹配的东西（D-21 把它定为
"时点态"）。所以"让规则用上占用窗"的正确做法不是往规则里塞算术，而是**在进推理前
把窗按 as_of 投影成时点态**。

三条铁律（都写进测试）：

1. **半开区间**：`From ≤ as_of < To` 才算占用。右端相等不算——列车 `[10,20)` 与
   `[20,30)` 在 20 时刻不冲突，这是 N13 就定下的约定，投影层不许另立标准。
2. **止端未知（`"open"`）不投影**。宁可少一条事实让系统答"不知道"，也不能把它当成
   "占用到永远"从而凭空证明一条结论。同时留下 `unbound` 诊断，谁都能看见这条窗。
3. **不改写知识库**。投影结果装进视图副本（`snapshot()`），原始事实一条不动；
   派生事实带 `kind="derived"`、`source="projection"` 与 `evidence`，可回溯到哪条窗。

还有一条**默认关闭**：不给 `as_of` 就不投影。没有"当前时刻"的默认值——默认时刻是最
容易把"不知道"伪装成"知道"的地方。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..tsrl.ast import Func
from .facts import Fact, FactStore
from .windows import MALFORMED, OK, OPEN, WINDOW_PRED, read_windows

#: 输出谓词：时点态。与 D-21 / `tfm.compile` 使用的名字必须一致。
OCCUPY_PRED = "Occupies"


@dataclass(frozen=True)
class Projection:
    """投影结果：一个可推理的视图副本 + 逐条窗的处置记录。"""

    store: FactStore
    #: 每条窗的处置：`{"train","section","from","to","state","why"}`
    rows: tuple[dict, ...] = ()
    diagnostics: tuple[str, ...] = ()
    derived: tuple[Fact, ...] = ()

    @property
    def n_derived(self) -> int:
        return len(self.derived)

    def to_dict(self) -> dict:
        return {"as_of_rows": len(self.rows), "derived": self.n_derived,
                "diagnostics": list(self.diagnostics),
                "rows": [dict(r) for r in self.rows]}


def _num(v) -> float | None:
    """把项取成浮点数；失败返回 `None`（不抛，因为输入来自外部事实）。

    N16：保留这个别名只为兼容旧的导入路径，读数一律走 `windows.number`。
    """
    from .windows import number
    return number(v)


def project_occupancy(store: FactStore, as_of: float, *,
                      pred_in: str = WINDOW_PRED,
                      pred_out: str = OCCUPY_PRED) -> Projection:
    """把 `as_of` 时刻成立的占用窗投影成 `pred_out` 时点事实。

    返回新的 `FactStore` 副本，原库不变。`as_of` 必须显式给出。
    窗的读取与"这窗是什么状态"由 `knowledge.windows` 统一判定（N16）。
    """
    out = store.snapshot()
    derived: list[Fact] = []
    rows: list[dict] = []
    diags: set[str] = set()

    existing = {f.text for f in store.facts() if f.pred == pred_out}

    for w in read_windows(store, pred=pred_in):
        row = {"train": w.train, "section": w.section,
               "from": "" if w.start is None else f"{w.start:g}",
               "to": "" if w.end is None else f"{w.end:g}", "state": "", "why": ""}
        rows.append(row)

        if w.state == MALFORMED:
            row["state"] = "malformed"
            row["why"] = f"起端不是数值：{w.fact}"
            diags.add("signature")
            continue
        if w.state == OPEN:
            # 止端未知：不投影。字符串 "open" 是正常形态，其它非数值也一律当未知。
            row["state"] = "open"
            row["why"] = "止端未知（open），不投影"
            diags.add("unbound")
            continue

        a, b = w.start, w.end
        if not (a <= as_of < b):
            row["state"] = "outside"
            row["why"] = f"as_of={as_of:g} 不在 [{a:g},{b:g}) 内"
            continue

        text = f"{pred_out}({w.train}, {w.section})"
        if text in existing:
            row["state"] = "dup"
            row["why"] = "库中已有同名时点事实，不重复派生"
            continue

        fact = Fact.from_ast(
            Func(pred_out, (w.args[0], w.args[1])),
            source="projection",
            kind="derived",
            t_recv=as_of,
            t_valid=(a, b),
            evidence=f"{w.fact} @ as_of={as_of:g}",
        )
        out.add(fact)
        derived.append(fact)
        existing.add(text)
        row["state"] = "projected"
        row["why"] = f"[{a:g},{b:g}) 含 {as_of:g}"

    return Projection(store=out, rows=tuple(rows),
                      diagnostics=tuple(sorted(diags)),
                      derived=tuple(derived))


__all__ = ["Projection", "project_occupancy", "OCCUPY_PRED", "WINDOW_PRED"]
