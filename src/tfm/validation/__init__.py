"""可信性保障层（M08 / M09）：冲突检测、冲突消解与审计日志。

对应 T/ITS 0293.4 §8.4（冲突检测机制、消解机制、溯源与解释）与 §8.5（增量更新的日志基础）。
"""

from .conflicts import Conflict, Resolution, detect_conflicts, resolve
from .audit import AuditLog

__all__ = ["Conflict", "Resolution", "detect_conflicts", "resolve", "AuditLog"]
