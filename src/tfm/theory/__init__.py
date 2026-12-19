"""TSWM 三性质的可执行检验（N9）。

**这不是定理证明机。** 它把 V2.0 §20.4 的三条性质写成可判定的命题，
在真实模块上找反例：找到反例就是真发现，找不到只能说"本次样本未被反驳"。

    from tfm.theory import leakage_trials, closure_trials, safety_trials, summarize

设计取舍与"能说什么/不能说什么"见 `docs/N9_DESIGN.md`。
"""

from .properties import Trial, closure_trials, leakage_trials, safety_trials, summarize

__all__ = ["Trial", "closure_trials", "leakage_trials", "safety_trials", "summarize"]
