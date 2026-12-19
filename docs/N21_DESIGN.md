# N21 设计：阈值冲突就拒判（决策 D-29）

## 1. 缺口

N19 定下"调用方 > 题面 > 库"的优先级，但库内**同一区段给出多个不同值**时，规则是"取 max"。
当时的文档已经写明：容量取大是**更宽松**、间隔取大**更严格**——方向相反，所以"取 max"不是
保守兜底，只是"确定"。这句话本身就是承认：这条规则会**确定地选一个可能错的值**。

本单元把它改掉：**两个及以上不同值 → 拒判**，让冲突浮上来。

## 2. 决策 D-29

`limits.resolve` 新增 `on_conflict: str = "refuse"`：

| 情形 | 结果 |
|---|---|
| 同区段 0 条 | `Threshold(None, "none", …)`（N19 行为不变） |
| 同区段 1 个值（重复声明同值也算 1 个） | `Threshold(v, "kb", …)` |
| 同区段 ≥2 个不同值，`on_conflict="refuse"` | `Threshold(None, "conflict", "…有 2 个不同值（1、3），无法断定哪个成立")` |
| 同区段 ≥2 个不同值，`on_conflict="max"` | 旧行为，`source="kb"`，note 里写明按 max 取 |

配套改动：

- 新增 `read_values()` 返回**去重升序**值表；`read_threshold()` 降级为兼容包装（仍取 max），
  注释里写明"新代码别用"。
- `check_capacity_kb` / `check_gap_kb` 新增 `threshold_policy: str = "refuse"`，冲突时返回
  `NOT_APPLICABLE` + 诊断码 **`threshold_conflict`**（不再是含糊的 `unbound`）。
- `explain/policy.py` 登记 `threshold_conflict → clarify`（理由："库内同一区段的阈值有多个
  不同值，必须指明采用哪一个"），并放进 `PRECEDENCE`。**不能**让它落到"谓词未实现"这种
  误判措辞上——那是说"我不会做"，而事实是"数据有矛盾，需要人定"。

## 3. 为什么"拒判"比"取 max"好

- 取 max 会把一个**人造的确定值**写进 `proof`，下游无法区分"库里只有一个值"和"库里有矛盾
  我挑了大的"；
- 冲突是**可修复的输入问题**（删掉旧事实即可），而错误结论会一直跟着数据集传播；
- 与 N8 以来的口径一致：端点未知不判、方向未知不判，阈值冲突同理。

## 4. 兼容性

| 调用 | 变化 |
|---|---|
| `resolve_capacity(s, sec)` 库里两值 | 由 `3.0/kb` 变为 `None/conflict` —— **行为变更，已改测试** |
| `check_capacity_kb(s, section=..., capacity=n)` | 不变（`caller` 优先，压过冲突） |
| `check_*(..., threshold_policy="max")` | 完全回到 N19 |
| `explain` 文本路径 | 不变：题面有数值时 `text` 优先，冲突不参与 |

## 5. 测试（+8 项）

`tests/test_limits.py`：

| 项 | 钉住什么 |
|---|---|
| 同值重复不算冲突 | 冗余声明不是矛盾，仍给 2 |
| 两个不同值默认冲突 | `source="conflict"`，note 列出两个值 |
| 显式降级 max | `on_conflict="max"` 得 3.0 且 note 写明 |
| 去重排序 | `read_values` 返回 `[2.0, 3.0]` |
| 容量冲突码 | `codes==("threshold_conflict",)` |
| 间隔冲突码 | 同上 |
| 显式值压过冲突 | `caller` 仍赢 |
| 策略 max 恢复旧行为 | 判 ENTAILED 且容量 3.0 |
| 动作登记 | `action_for(("threshold_conflict",)) == "clarify"` |

`tests/test_explain.py` 的"每个码都要有动作"闸门同步放宽到 `{negation, threshold_conflict}`。

## 6. 真实结果

`python bench/check_runner.py`（E2 实测）：**阈值来源 8/8**（新增 3 行：冲突拒判 / 冲突+调用方 / 冲突+降级 max），其余 B2 15/15、留出 8/8、KB 3/3、方向 6/6 未回退，`exit=0`。

全量测试 **1385 passed / 0 failed**（N20 为 1377，+8）。

## 7. 已知限制

1. **`explain` 的文本路径目前触不到这个冲突**：`check_text` 要有题面数值才会判成容量题，
   而题面一旦给了数值，`text` 就压过了库，冲突不会发生。所以冲突只能通过 API 触发。
   这不是 bug，是路径顺序的结果；要改得动 `check_text` 的意图判定（影响面大），
   单独立单元，已写入 HANDOFF §9。
2. 冲突只看"值不同"，不看**来源**：两条都来自同一份旧数据也照样算冲突。
3. 冲突不区分"更可信的事实"（如带时间戳/带出处的新值），现在一律平等对待。
4. `read_threshold()` 仍取 max，属于遗留兼容接口——它现在可能给出与 `resolve()` 不同的答案，
   新代码不应调用（已在 docstring 标注）。
