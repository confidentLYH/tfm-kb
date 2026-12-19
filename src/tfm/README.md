# L0 代码包（P0 阶段为空）

本目录在 P0 阶段**刻意保持为空**：按项目纪律，模块须先通过设计评审，才允许编码。

P1 起按下表建立子包，每个子包对应 `docs/MODULE_DEPENDENCIES.md` 的模块编号：

| 子包 | 模块 | 首次实现阶段 |
|---|---|---|
| `tfm/common/` | 配置、ID、时间语义、IO、日志、随机源 | P1 |
| `tfm/tsrl/` | M01 词法、M02 语法、M03 静态语义、M04 术语库 | P1 |
| `tfm/knowledge/` | M05 事实库、M06 规则库 | P2 |
| `tfm/reasoning/` | M07 推理引擎 | P2 |
| `tfm/tswm/` | M08 世界模型内核、M09 主体认知、M10 推演与因果 | P3 |
| `tfm/llm/` | M11 语言模型适配 | P4 |
| `tfm/multimodal/` | M12 多模态抽取 | P4.5 |
| `tfm/optimization/` | M13 语义→数学模型 | P5 |
| `tfm/validation/` | M14 验证与审计 | P2 起 |
| `tfm/simulation/` | M15 仿真执行 | P6 |
| `tfm/visualization/` | M16 交互与呈现 | P7 |
| `tfm/experiments/` | M17 基准与实验 | P8 |

先读：`docs/MODULE_DEPENDENCIES.md` §3（依赖规则）与 §4（接口契约）。

**M11 现状（N35 / D-43）**：`tfm/llm/` 目前只有**输出契约**（`contract.py`：`ask_json` / `caveats_of` /
`dumps` / `tool_schema`），**不含**模型调用、提示词管理与多轮管理。别把它当成"M11 已完成"。

