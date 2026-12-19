"""面向大模型的输出契约（N35 / D-43）。

这一层不实现推理，也不调用任何模型。它解决的问题是：**本系统此前只会说人话**。
一句「余量 1 列（不等于可加开一列车）」写在散文里，上游大模型要么照抄、要么漏掉限定语，
于是"余量 1"被它当成"可以加一列车"。把结论、证据、限制条件一起做成机器可读的结构，
才是"给大模型用"的样子。

三个出口：

| 函数 | 用途 |
|---|---|
| `ask_json(q)` | 一句中文 → 结构化结果（结论 + 检查细节 + 限制条件） |
| `tool_schema()` | function-calling 的工具定义，供上游注册 |
| `caveats_of(ans)` | 从检查细节派生"不能说的话"，机器化地跟着结论走 |
"""

from __future__ import annotations

from .contract import (SCHEMA_VERSION, TOOL_NAME, ask_json, caveats_of, dumps,
                       tool_schema)

__all__ = ["SCHEMA_VERSION", "TOOL_NAME", "ask_json", "caveats_of", "dumps",
           "tool_schema"]
