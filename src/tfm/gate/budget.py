"""判定预算：把"算不完"变成显式的 `TIMEOUT`，而不是伪装成"不成立"。

设计取舍：
- 计**规则展开次数**而非事实数——事实多不等于难，分支多才难；
- 墙钟每 `check_every` 步查一次，避免 `time.perf_counter()` 成为热路径；
- 超限抛异常而不是返回哨兵值，避免上层忘记检查（`prove` 内部层级很深，
  返回值要被一路透传，容易漏）。
"""

from __future__ import annotations

import time
from dataclasses import dataclass


class BudgetExceeded(Exception):
    """步数或墙钟超限。"""

    def __init__(self, kind: str, limit: float, steps: int) -> None:
        super().__init__(f"预算超限：{kind}（上限 {limit}，已用 {steps} 步）")
        self.kind = kind
        self.limit = limit
        self.steps = steps


@dataclass(frozen=True)
class Budget:
    """预算配置。`None` 表示该维度不限。"""

    steps: int | None = 20000
    seconds: float | None = 2.0
    check_every: int = 64


class Meter:
    """一次判定对应一个计量器；`prove` 在每次规则展开时调用 `tick()`。"""

    __slots__ = ("budget", "steps", "_t0", "_next")

    def __init__(self, budget: Budget | None = None) -> None:
        self.budget = budget or Budget()
        self.steps = 0
        self._t0 = time.perf_counter()
        self._next = self.budget.check_every

    def tick(self) -> None:
        self.steps += 1
        b = self.budget
        if b.steps is not None and self.steps > b.steps:
            raise BudgetExceeded("steps", b.steps, self.steps)
        if b.seconds is not None and self.steps >= self._next:
            self._next = self.steps + b.check_every
            elapsed = time.perf_counter() - self._t0
            if elapsed > b.seconds:
                raise BudgetExceeded("seconds", b.seconds, self.steps)

    @property
    def elapsed(self) -> float:
        return time.perf_counter() - self._t0
