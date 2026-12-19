"""应答模式层（N74 / D-89）。

    from tfm.modes import answer_definition, looks_definitional, terms

目前只接了 M1 释义（`define`）。M2 判定仍走原管线（`explain.answer`），
M3 计算走 `numeric`，M4/M5 尚未实现。**不在这里假装有 M4/M5**。
"""

from . import define, router, terms
from .define import answer as answer_definition
from .router import looks_definitional, target_of

__all__ = ["answer_definition", "looks_definitional", "target_of",
           "define", "router", "terms"]
