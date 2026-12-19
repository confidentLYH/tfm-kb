"""N5：一类数值/优化任务（K5）。

    from tfm.numeric import solve, verified
    res = verified(solve("某区段通行能力 1800 veh/h，需求 1950 veh/h。超出多少？"))
    res.status, res.value      # 'REFUTED', 150.0

`solve` 只负责算；`verified` 再用另一条代码路径复算一遍，复算不过就加 `numeric` 诊断。
"""

from .tasks import NumericResult, TASKS, solve, verify, verified
from .units import Quantity, parse_quantities

__all__ = [
    "solve", "verify", "verified", "NumericResult", "TASKS",
    "Quantity", "parse_quantities",
]
