"""应答模式层（N74 释义 / N75 计算卡 / N76 能力自述 / N77 转交 / N80 元信息）。

    from tfm.modes import answer_definition, answer_capability, terms

分工：

- **M1 释义**（`define`）：查 `data/terms/terms.jsonl`，A 级照抄原文 / P 级自曝是项目定义 / D 级说没收录。
- **M3 计算**（`numeric`）：不算在本层，但「可复算卡」在 `numeric.card`，答案由
  `explain.answer._answer_numeric` 标成 `mode="compute"`、`grade="B"`。
- **M6 自述**（`capability`）：问"你能干什么"时给结构化能力清单，数字取自当前代码。
- **M2 判定**仍走原管线，不从这里分叉。
- **M6 转交**（`handoff`）：四类做不了的事各给一张交接单（缺什么 / 从哪来 / 我能答的那一小块）。
- **M7 元信息**（`meta`）：问"这个系统自己"——谓词出自哪条、契约字段、怎么调、数据哪来、
  多少条、能不能私有化。数字一律现场数。
- **M4 估计 / M5 方案**尚未实现，**不在这里假装有**。

路由顺序：释义 → 自述 → 转交 → 元信息 → （落到）判定/计算。前四个都不许抢带数字的句子。
"""

from . import capability, define, handoff, integrity, meta, router, terms
from .capability import answer_capability, looks_capability
from .handoff import answer_handoff, looks_handoff
from .integrity import answer_fabrication_request, looks_fabrication_request
from .define import answer as answer_definition
from .meta import answer_meta, looks_meta
from .router import looks_definitional, target_of

__all__ = ["answer_definition", "looks_definitional", "target_of",
           "answer_capability", "looks_capability",
           "answer_handoff", "looks_handoff",
           "answer_fabrication_request", "looks_fabrication_request",
           "answer_meta", "looks_meta",
           "capability", "define", "handoff", "integrity", "meta", "router", "terms"]
