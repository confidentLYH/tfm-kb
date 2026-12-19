"""阈值来源：容量与最小间隔的数值从哪里来，必须可审计（N19 / 决策 D-27）。

**这一层存在的理由是"别假装"**。此前 `check_capacity_kb(store, capacity=1)` 的 `1` 由调用方
给或从题面正则抠；没人能说清"1 是哪来的"。查过 T/ITS 0293 五份原文（`docs/_sources/`）：

- 只有 `HasTruckCapacity`、`HasTrainCapacity`（**列车载客/载货容量**）；
- 和"最长答复间隔"（消息交互参数）；
- **没有**"区段容量"或"最小追踪间隔"的数值条款。

所以"容量/间隔从标准条款抽值"在 T/ITS 0293 上**走不通**。这不是实现没做完，是标准里没有。
既然如此，工程阈值就只能来自"调用方"或"题面"，且必须在结果里标出来源——
否则一个手填的 `1` 会被下游误读成"标准规定"。

优先级（D-27）：**调用方显式参数 > 题面数值 > 知识库事实 > 无**。
理由：显式传参是最强意图；题面是本次提问的上下文；知识库事实是默认值，最弱。
"""

from __future__ import annotations

from dataclasses import dataclass

#: 区段容量事实谓词（本地扩展，非国标谓词）
CAPACITY_PRED = "HasSectionCapacity"
#: 最小追踪间隔事实谓词（本地扩展，非国标谓词）
GAP_PRED = "HasMinHeadway"

#: `Threshold.source` 的取值
CALLER = "caller"
TEXT = "text"
KB = "kb"
NONE = "none"
#: 库内同一区段有多个不同值（D-29）
CONFLICT = "conflict"


@dataclass(frozen=True)
class Threshold:
    """一个阈值及其来源。`value is None` 表示三处都没有，调用方必须拒判。"""

    value: float | None
    source: str
    note: str

    @property
    def known(self) -> bool:
        return self.value is not None

    def as_dict(self) -> dict:
        return {"value": self.value, "source": self.source,
                "note": self.note, "known": self.known}


def _label(arg) -> str:
    from ..knowledge.windows import label
    return label(arg)


def read_values(store, pred: str, section: str) -> list[float]:
    """读某区段某阈值的**全部**声明值（去重，升序）。"""
    vals: set[float] = set()
    for fact in store.facts():
        atom = fact.atom
        if atom.name != pred or len(atom.args) != 2:
            continue
        if _label(atom.args[0]) != section:
            continue
        raw = getattr(atom.args[1], "value", None)
        if isinstance(raw, bool) or raw is None:
            continue
        try:
            vals.add(float(raw))
        except (TypeError, ValueError):
            continue
    return sorted(vals)


def read_threshold(store, pred: str, section: str) -> tuple[float | None, str]:
    """兼容旧接口：多条时返回 max。**新代码别用**，用 `read_values` 或 `resolve`。"""
    vals = read_values(store, pred, section)
    if not vals:
        return None, ""
    return max(vals), f"{pred}({section}) 共 {len(vals)} 个不同值，取最大 {max(vals):g}"


def resolve(store, section: str | None, *, pred: str,
            explicit: float | None = None,
            text_value: float | None = None,
            on_conflict: str = "refuse") -> Threshold:
    """按 D-27 的优先级解析阈值；库内多条不同值时按 D-29 处理。

    `on_conflict`：

    - `"refuse"`（默认）：同区段存在**两个及以上不同值** → 返回 `source="conflict"`、
      `value=None`，由调用方拒判。理由：容量取大更宽松、间隔取大更严格，取 max 不是"安全"，
      只是"确定"，而"确定地选一个错值"不如"承认冲突"。
    - `"max"`：旧行为（N19），保留以便需要时显式降级。
    """
    if explicit is not None:
        return Threshold(float(explicit), CALLER, "调用方显式传入")
    if text_value is not None:
        return Threshold(float(text_value), TEXT, "题面给出的数值")
    if store is not None and section is not None:
        vals = read_values(store, pred, section)
        if len(vals) == 1:
            return Threshold(vals[0], KB, f"{pred}({section}) 唯一值 {vals[0]:g}")
        if len(vals) > 1:
            listed = "、".join(f"{v:g}" for v in vals)
            if on_conflict == "max":
                return Threshold(vals[-1], KB,
                                 f"{pred}({section}) 有 {len(vals)} 个不同值（{listed}），"
                                 f"按 max 取 {vals[-1]:g}")
            return Threshold(None, CONFLICT,
                             f"{pred}({section}) 有 {len(vals)} 个不同值（{listed}），"
                             f"无法断定哪个成立")
    return Threshold(None, NONE,
                     f"调用方未给、题面未给、库中无 {pred}({section}) 事实")


def resolve_capacity(store, section, *, explicit=None, text_value=None,
                     on_conflict: str = "refuse") -> Threshold:
    return resolve(store, section, pred=CAPACITY_PRED, explicit=explicit,
                   text_value=text_value, on_conflict=on_conflict)


def resolve_min_gap(store, section, *, explicit=None, text_value=None,
                    on_conflict: str = "refuse") -> Threshold:
    return resolve(store, section, pred=GAP_PRED, explicit=explicit,
                   text_value=text_value, on_conflict=on_conflict)


__all__ = ["CAPACITY_PRED", "GAP_PRED", "CALLER", "TEXT", "KB", "NONE", "CONFLICT",
           "Threshold", "read_values", "read_threshold", "resolve",
           "resolve_capacity", "resolve_min_gap"]
