"""题面时刻识别（N30 / D-38；N31 改为委托编译层的唯一实现）。

为什么单独一层：`check_speed_kb(as_of=…)`（N29）只有拿到数值才能按占用窗定位区段，
而用户不会按 API 说话。这一层只做一件事——**从中文里读出时刻，读不出就不猜**。

**实现只有一份**：真正解析在 `tfm.compile.compiler.find_clock`（N31 合并）。
N30 初版在这里另写了一份正则，与 `compile.clock` 并存——两份实现各自演化正是 D-20 的病根，
已在 N31 合并。本模块现在只负责"要不要读"（`is_question`）和"包成可审计的 `TimePoint`"。

刻度约定：库里的时刻是无量纲数值，本仓库夹具与 seeds 统一按**小时**写，
所以"15 时"→15.0、"14:30"→14.5、"15 时半"→15.5。
**不设 24 小时上限**——seeds 里就有"180 时""210 时"这种跨日写法（见 `docs/N31_DESIGN.md` §2）。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..compile.compiler import find_clock


@dataclass(frozen=True)
class TimePoint:
    """题面读出的时刻。`source` 是原文片段，用于回溯"凭什么填了这个数"。"""

    hour: float
    source: str

    def __str__(self) -> str:  # pragma: no cover - 仅调试用
        return f"{self.hour:g}（{self.source}）"


def parse_time(text: str) -> TimePoint | None:
    """从一句中文里读出时刻；读不出返回 `None`（调用方保持原行为）。"""
    hit = find_clock(text)
    return TimePoint(hit[0], hit[1]) if hit else None


def is_question(text: str) -> bool:
    """只在**问句**上自动填时刻。

    陈述句（"T1 在 15 时占用 BC 段"）里的时刻是**内容**，不是提问的语境；
    把它当 `as_of` 会顺手改掉事实可见性，属于越界。所以这里严格限在问句形态。
    """
    return any(k in text for k in ("是否", "是不是", "吗", "?", "？", "多少", "何时", "几时"))


__all__ = ["TimePoint", "parse_time", "is_question"]
