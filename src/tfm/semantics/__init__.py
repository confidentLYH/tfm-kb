"""统一主张抽象（N10）：`Claim` + 四个适配器 + 交叉统计。

    from tfm.semantics import from_decision, profile
    c = from_decision(gate.decide("SpeedWarning(T1)", as_of=20.0))
    c.status, c.grade      # 'UNKNOWN', 'evidence'
    profile([c])           # {'n': 1, 'by_grade': {'evidence': 1}, ...}

设计动机（为什么不是简单的字段对齐）见 `docs/N10_DESIGN.md`。
"""

from .claim import (
    CODE_GRADE,
    GRADE_PRECEDENCE,
    GRADES_ZH,
    STATUSES,
    Claim,
    from_check,
    from_compiled,
    from_decision,
    from_numeric,
    profile,
)

__all__ = [
    "CODE_GRADE", "GRADE_PRECEDENCE", "GRADES_ZH", "STATUSES", "Claim",
    "from_check", "from_compiled", "from_decision", "from_numeric", "profile",
]
