"""语义编译（N4 v0.1）：受控中文 → 结构化断言（claims）与可入库事实（facts）。

**这不是通用语义理解**。它是模板编译器：归一化 → 有序模板匹配 → 结构化构造，
匹配不上就显式报"无法表达"。设计取舍见 `docs/N4_DESIGN.md`。

    from tfm.compile import compile_text
    c = compile_text("T1 自 10:00 起占用区段 B—C。")
    c.status, c.claims      # 'ENTAILED', (('Occupies','T1','Section_BC'),
                            #             ('Occupancy','T1','Section_BC',10.0,'Open'))
"""

from .compiler import (
    Compiled,
    PATTERNS,
    clock,
    compile_text,
    negated,
    normalize,
    section_id,
    to_tsrl,
    train_id,
)

__all__ = [
    "Compiled", "clock", "compile_text", "negated", "normalize",
    "section_id", "to_tsrl", "train_id", "PATTERNS",
]
