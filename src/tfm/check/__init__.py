"""结构约束检查（N8）：容量、最小间隔、拓扑、单位。

    from tfm.check import check_text
    r = check_text("区段 B—C 容量为 1。T1 占用 [10,20)，T2 占用 [18,23)。")
    r.kind, r.status     # 'capacity', 'CONFLICT'

N13 起多一条**知识库入口**（同一套区间算术，同一个 `CheckResult`）：

    from tfm.check import check_capacity_kb
    r = check_capacity_kb(store, section="Section_BC", capacity=1)

设计取舍见 `docs/N8_DESIGN.md` 与 `docs/N13_DESIGN.md`。
"""

from .core import CHECKS, CheckResult, check_text
from .kb import check_capacity_kb, check_gap_kb, occupancy_windows
from .speed import check_speed_kb, sections_at, sections_of, trains_with_speed

__all__ = ["CHECKS", "CheckResult", "check_text",
           "check_capacity_kb", "check_gap_kb", "occupancy_windows",
           "check_speed_kb", "sections_of", "sections_at", "trains_with_speed"]

