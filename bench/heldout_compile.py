"""N4 v0.1 的**留出集**：不在 bench 里的新句子，用来揭穿"模板过拟合"。

每条都是我按同一领域、**不同措辞**新写的，没有参与任何调参。
把它们与 B1 的 15 条分开报分，是这个模块唯一诚实的评估方式。
"""

from __future__ import annotations

#: (文本, 期望状态, 期望 claims, 说明)
HELDOUT: tuple[tuple[str, str, tuple[tuple, ...], str], ...] = (
    ("T3 的运行速度是 96 km/h。", "ENTAILED", (("HasTrainSpeed", "T3", 96.0),),
     "换动词：运行速度是"),
    ("T5 从 8:30 开始占用 BC 区段。", "ENTAILED",
     (("Occupies", "T5", "Section_BC"), ("Occupancy", "T5", "Section_BC", 8.5, "open")),
     "换时间写法与区段写法"),
    ("区段 B—C 显示红灯，T2 在该区段，是否须停车？", "ENTAILED", (("MustStop", "T2"),),
     "红灯在前、动词换成须停车"),
    ("T4 速度 140 km/h，限速 100 km/h，是否超速？", "ENTAILED",
     (("SpeedWarning", "T4"),), "其它数值"),
    ("T6 打算更换到发线。", "NOT_APPLICABLE", (), "意图类，应报无法表达"),
    ("今天天气不错。", "NOT_APPLICABLE", (), "域外文本"),
    ("T8 占用区段 A—B。", "NOT_APPLICABLE", (), "缺起始时刻，不得默认填 0"),
    ("T9 以 118 km/h 通过区段 B—C。", "ENTAILED", (("HasTrainSpeed", "T9", 118.0),),
     "速度表述前置"),
    ("所有列车遇红灯必须停车。", "NOT_APPLICABLE", (), "主体不明确"),
    ("T1 的限速是 120 km/h。", "NOT_APPLICABLE", (), "限速声明，v0.1 不支持"),
)
