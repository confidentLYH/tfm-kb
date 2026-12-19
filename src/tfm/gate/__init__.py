"""守门器（N2 / K4）：把"能不能证"升级成六态判定。

    from tfm.gate import Gate, Budget, Verdict

    gate = Gate(store, rules, ontology)
    d = gate.decide("HasTrainSpeed(T1, 118)", as_of=35.0)
    d.verdict, d.codes        # Verdict.ENTAILED, ()

设计见 `docs/N2_DESIGN.md`。N3 会加入 `agent` 与双时间；N4 加入自然语言编译；
N5 加入数值/优化；N2 只负责判定骨架与归因。
"""

from .budget import Budget, BudgetExceeded, Meter
from .core import Gate, goal_of
from .verdict import CODES, Decision, Finding, Verdict

__all__ = [
    "Gate", "goal_of", "Budget", "BudgetExceeded", "Meter",
    "Verdict", "Decision", "Finding", "CODES",
]
