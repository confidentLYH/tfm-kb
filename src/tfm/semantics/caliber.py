"""口径审计（N39 / 决策 D-50）。

## 为什么单开一层

`check` 层一直在做算术，但算术的前提是**符号怎么读**。两条口径最容易出事：

1. **速度单位**：`HasTrainSpeed(T1, 30)` 里的 `30` 是 km/h 还是 m/s？
   30 km/h 是慢车，30 m/s 是 108 km/h 的快车。同一个数字，结论相反。
2. **区间端点开闭**：`[10,20)` 与 `(10,20]` 只差一个时刻，但那个时刻恰好决定
   「两车是否同时在场」（见 `check/core.py` 的 `Interval`）。

N39 之前的处置是「默认按 km/h 读」「默认当半开读」，然后照算不误，也不说。
这不是猜错，是**把默认值冒充成事实**：数据里根本没写单位，答案里却写
「30 km/h 未超过限速 80 km/h」，读的人无从知道这句话底下压着一个假设。

## 本层的规则

- 单位**已声明** → 按声明换算，正常判，`chosen` 记该读法。
- 单位**未声明** → 把候选读法各算一遍：
  - 结论相同 → 允许判（默认 km/h），但 `sensitive=False` 必须能查出来，
    调用方要在证据里写明「按默认读法」，不能让人以为单位是已知的；
  - 结论相反 → `sensitive=True`、`chosen=None`，**拒判**，并把两种读法摊开。
    理由：此时任何一个结论都是 50% 概率的硬答，而硬答正是幻觉的定义。

本层不猜、不取平均、不按「哪个更常见」偏向。它只做一件事：
**把口径假设变成可检查的字段**。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..numeric.units import SPEED_TO_KMH, speed_to_kmh

#: 未声明单位时按哪种读法判（仅当两种读法同结论时才允许用）
DEFAULT_SPEED_UNIT = "km/h"
#: 候选读法：默认 + 最常见的误读
CANDIDATE_UNITS = (DEFAULT_SPEED_UNIT, "m/s")
#: 单位声明事实（本地扩展，非国标谓词）
SPEED_UNIT_PRED = "SpeedUnit"

#: 判定状态（与 `check.core` 的三值对齐）
ENTAILED = "ENTAILED"
REFUTED = "REFUTED"

# ---------------------------------------------------------------- N40 / D-51
#: 读法从哪来。这三者的**可复核程度不同**，不能压成一个 bool：
#: - `text`：题面原文可逐字核对；
#: - `kb`：库内字段声明，要查库；
#: - `default`：什么都没有，用了默认读法——只能看约定本身；
#: - `convention`：结构里没有该字段（如 `Occupancy/4` 无开闭），按约定读。
FROM_TEXT = "text"
FROM_KB = "kb"
FROM_DEFAULT = "default"
FROM_CONVENTION = "convention"
SOURCES = (FROM_TEXT, FROM_KB, FROM_DEFAULT, FROM_CONVENTION)

_EPS = 1e-9


def _label(arg) -> str:
    from ..knowledge.windows import label

    return label(arg)


def declared_unit(store, subject: str, *, pred: str = SPEED_UNIT_PRED) -> str | None:
    """库内是否声明了该主体的速度单位（`SpeedUnit(T1, "m/s")`）。

    多个不同声明按冲突处理：返回 `None` 并让调用方再拿 `declared_units` 看明细——
    这里不替谁挑一个。
    """
    got = declared_units(store, subject, pred=pred)
    return got[0] if len(got) == 1 else None


def declared_units(store, subject: str, *, pred: str = SPEED_UNIT_PRED) -> list[str]:
    """该主体声明过的全部单位（去重、保序）。"""
    out: list[str] = []
    if store is None:
        return out
    for fact in store.facts():
        atom = fact.atom
        if atom.name != pred or len(atom.args) != 2:
            continue
        if _label(atom.args[0]) != subject:
            continue
        raw = getattr(atom.args[1], "value", None)
        unit = raw if isinstance(raw, str) else None
        if unit in SPEED_TO_KMH and unit not in out:
            out.append(unit)
    return out


@dataclass(frozen=True)
class Reading:
    """一种读法下的结果。`margin` 为正表示超限幅度（km/h）。"""

    unit: str
    kmh: float
    verdict: str
    margin: float

    def as_dict(self) -> dict:
        return {"unit": self.unit, "kmh": round(self.kmh, 6),
                "verdict": self.verdict, "margin": round(self.margin, 6)}


@dataclass(frozen=True)
class SpeedCaliber:
    """一次速度口径审计的全部结论。`chosen is None` 意味着**不能判**。

    `source`（N40 / D-51）说明 `chosen` 的读法是哪儿来的：题面原文、库内声明、
    还是默认。只有 `default` 才是「我们替数据做的决定」，其余两种都能回溯到一条记录。
    """

    value: float
    limit_kmh: float
    declared: str | None
    readings: tuple[Reading, ...]
    sensitive: bool
    chosen: Reading | None
    note: str
    source: str = FROM_DEFAULT
    unexplained: tuple[str, ...] = field(default=())

    def as_dict(self) -> dict:
        return {"value": self.value, "limit_kmh": self.limit_kmh,
                "declared": self.declared,
                "readings": [r.as_dict() for r in self.readings],
                "sensitive": self.sensitive,
                "chosen_unit": self.chosen.unit if self.chosen else None,
                "source": self.source,
                "note": self.note,
                "unexplained": list(self.unexplained)}


def _read(value: float, limit_kmh: float, unit: str) -> Reading:
    kmh = speed_to_kmh(value, unit)
    margin = kmh - limit_kmh
    verdict = REFUTED if margin > _EPS else ENTAILED
    return Reading(unit, kmh, verdict, margin)


def audit_speed(value: float, limit_kmh: float, *,
                declared: str | None = None,
                declared_from: str | None = None,
                candidates: tuple[str, ...] = CANDIDATE_UNITS) -> SpeedCaliber:
    """审一次速度口径。

    `declared` 非空即视为已声明单位，只算一种读法；否则按 `candidates` 各算一遍。

    `declared_from`（N40 / D-51）：这个声明是谁给的——`"text"` 表示题面原文写了，
    `"kb"` 表示库内 `SpeedUnit` 声明。不传按 `"kb"`（多数调用点声明来自库）。
    来源只影响 `source` 字段与措辞，不影响结论。
    """
    if declared is not None:
        one = _read(value, limit_kmh, declared)
        src = declared_from or FROM_KB
        where = "题面写明" if src == FROM_TEXT else (
            "库内声明" if src == FROM_KB else f"来源 {src} 声明")
        return SpeedCaliber(value=value, limit_kmh=limit_kmh, declared=declared,
                            readings=(one,), sensitive=False, chosen=one,
                            note=f"{where}单位为 {declared}，按其换算", source=src)
    readings = tuple(_read(value, limit_kmh, u) for u in candidates)
    verdicts = {r.verdict for r in readings}
    if len(verdicts) == 1:
        chosen = readings[0]  # 默认读法（candidates 首位）
        return SpeedCaliber(value=value, limit_kmh=limit_kmh, declared=None,
                            readings=readings, sensitive=False, chosen=chosen,
                            note=f"未声明单位；{'/'.join(candidates)} 两种读法结论相同"
                                 f"（均为 {chosen.verdict}），按默认 {DEFAULT_SPEED_UNIT} 判",
                            source=FROM_DEFAULT)
    shown = "；".join(f"按 {r.unit} 读 = {r.kmh:g} km/h（{r.verdict}）" for r in readings)
    return SpeedCaliber(value=value, limit_kmh=limit_kmh, declared=None,
                        readings=readings, sensitive=True, chosen=None,
                        note=f"未声明单位且两种读法结论相反：{shown}",
                        source=FROM_DEFAULT)


__all__ = ["DEFAULT_SPEED_UNIT", "CANDIDATE_UNITS", "SPEED_UNIT_PRED", "ENTAILED",
           "REFUTED", "FROM_TEXT", "FROM_KB", "FROM_DEFAULT", "FROM_CONVENTION",
           "SOURCES", "Reading", "SpeedCaliber", "declared_unit", "declared_units",
           "audit_speed"]
