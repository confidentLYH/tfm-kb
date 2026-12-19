"""单位与量值：把中文/英文混写的数量统一到秒或"纯数"。

只做三件事：认出数量、认出单位、换到基准单位。**不做四则运算**——那在 `tasks.py`。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: 单位 → 换算到秒的系数。`None` 表示"纯数"，不参与单位换算。
TO_SECONDS: dict[str, float] = {
    "s": 1.0, "sec": 1.0, "秒": 1.0,
    "min": 60.0, "分钟": 60.0, "分": 60.0,
    "h": 3600.0, "小时": 3600.0, "时": 3600.0,
}

#: 不做时间换算的单位（比率、速度），只用于识别"这是个带单位的量"。
#: N39（D-50）：补进 `m/s` 一族——此前 `parse_quantities("30 m/s")` 只认出裸数字 30，
#: 单位被整段丢掉，于是"30 m/s"与"30 km/h"在数值层长得一模一样。
NON_TIME_UNITS = ("veh/h", "km/h", "辆/h", "车/h",
                  "m/s", "米/秒", "mps", "千米/时", "公里/小时")

#: N39（D-50）：速度单位 → 换算到 km/h 的系数。
#: 这张表是"口径"的唯一真相：谁说 30 是 30 什么，都查这里。
SPEED_TO_KMH: dict[str, float] = {
    "km/h": 1.0, "kmh": 1.0, "千米/时": 1.0, "公里/小时": 1.0,
    "m/s": 3.6, "米/秒": 3.6, "mps": 3.6,
}


def speed_to_kmh(value: float, unit: str) -> float:
    """把速度换成 km/h。不认识的单位**报错**，不默认当 km/h。"""
    if unit not in SPEED_TO_KMH:
        raise ValueError(f"未登记的速度单位：{unit}")
    return float(value) * SPEED_TO_KMH[unit]

_UNIT_ALT = "|".join(sorted((*TO_SECONDS, *NON_TIME_UNITS), key=len, reverse=True))
_QTY_RE = re.compile(rf"(\d+(?:\.\d+)?)\s*({_UNIT_ALT})")


@dataclass(frozen=True)
class Quantity:
    value: float
    unit: str | None
    raw: str

    @property
    def is_time(self) -> bool:
        return self.unit in TO_SECONDS

    def in_seconds(self) -> float:
        if self.unit is None:
            raise ValueError(f"{self.raw}：无量纲，不能换算成秒")
        if self.unit in NON_TIME_UNITS:
            raise ValueError(f"{self.raw}：{self.unit} 不是时间单位")
        return self.value * TO_SECONDS[self.unit]

    def __str__(self) -> str:  # pragma: no cover - 仅调试用
        return f"{self.value}{self.unit or ''}"


def parse_quantities(text: str) -> list[Quantity]:
    """按出现顺序取出所有"数字 + 单位"。无单位数字不算——那多半是序号或代号。"""
    out: list[Quantity] = []
    for m in _QTY_RE.finditer(text):
        out.append(Quantity(float(m.group(1)), m.group(2), m.group(0)))
    return out


def same_unit_group(qs: list[Quantity]) -> bool:
    return len({q.unit for q in qs}) == 1


def speed_unit_of(text: str) -> str | None:
    """题面里出现的第一个速度单位（`m/s` / `km/h` 一族）。没有就 `None`。

    只回答"写的是哪个"，不做换算、不做默认。
    """
    for q in parse_quantities(text):
        if q.unit in SPEED_TO_KMH:
            return q.unit
    return None


__all__ = ["TO_SECONDS", "NON_TIME_UNITS", "SPEED_TO_KMH", "Quantity",
           "parse_quantities", "same_unit_group", "speed_to_kmh", "speed_unit_of"]
