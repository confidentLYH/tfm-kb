# N14 设计：把 KB 检查接进 `explain.answer` 的主流程

> 一句话：N13 造好了"读库做检查"的函数，但没人调用它——回答层仍然只认题面正则。
> 这一单元把它接到路由里，并让"库里有 facts"真正改变答案。

## 1 缺口

N13 的 `check_capacity_kb` / `check_gap_kb` 是库函数，`explain.answer()` 从头到尾没碰过它们。
所以出现一种荒谬情况：库里明明有 `Occupancy(T1, Section_BC, 10, "open")`，
回答层照样拿题面里的 `[10,20)` 去算峰值，然后给出一个"可证成立"的结论——
**库里说"不知道"，系统说"没问题"**。这正是手册 §20.4 三性质里"不许把未知当无"要禁的行为。

## 2 设计

只动两个文件：`src/tfm/explain/answer.py`（路由）、`src/tfm/check/core.py`（意图优先）。

| 改动 | 位置 | 语义 |
|---|---|---|
| `_kb_check(text, store, kind)` | answer.py | 取区段 → 库里有窗 → 走 `check_*_kb`；否则返回 `None` 表示"不归 KB 管" |
| `_answer_check(text, *, store)` | answer.py | 先 `check_text` 定 kind，再试 KB；trace 记 `check:source=kb\|text` |
| clarify 问句 | answer.py | 走 KB 时用 `r.note`（"占用窗端点未知（open）：T1"）当问句，不再问泛泛的"容量或区间" |
| `_ASKS_GAP` + 顺序切换 | check/core.py | 题面明问"最小间隔"时把间隔检查提到容量之前 |

三条硬约束：

1. **库里有的，以库为准**。库里有该区段的窗，就不许再用题面区间绕过；库里 open → 只答未知。
2. **库里没有的，回落文本**，答案与 N13 之前逐字相同（不改变既有行为）。
3. **来源必须可审计**：每条结构题答案的 trace 里都有 `check:source=kb` 或 `check:source=text`。

### 2.1 顺手修的两处真缺陷（都是实测撞出来的）

- **数值层截胡结构题**：`"…至少间隔 2 个时间单位… 是否满足最小间隔？"` 被 `numeric` 判成
  `unit_convert` 且缺参，于是回答层直接给"澄清"，永远走不到间隔检查。现在数值层若只是
  `NOT_APPLICABLE + clarify`，先让结构层表态；结构层能给结论（或给出基于 KB 的追问）就用它。
- **`verify()` 键缺失崩链**：`unit_convert` 分支硬取 `p["expected_s"]`，遇到缺参的
  `NOT_APPLICABLE` 直接 `KeyError`。改为 `.get` + "换算所需输入齐全" 失败检查，
  既不崩、也不假装核对过。同时**没有**对 `NOT_APPLICABLE` 一律短路——`under_specified`/`none`
  两类拒答本身也要被核对（否则 B5 独立复算会从 15/15 掉到 12/15，实测过）。
- **容量题吞掉间隔题**：`check_text` 固定顺序把"容量为 1。……至少间隔 2……是否满足最小间隔"
  一律判成容量题，答非所问。改为意图优先（`_ASKS_GAP`），两类仍各算各的，只是谁先回答。

## 3 语料与场景

`bench/n6_scenarios.py` 新增 `KB_CAPACITY`（两条 `Occupancy` 事实）与场景
`s9-容量走知识库`：题面只给容量值，不给区间，占用窗全在库里。原 8 场景不动，现 **9/9 通过**。

## 4 测试

新增 `tests/test_explain_kb.py`（7 项）：

| 测试 | 钉住什么 |
|---|---|
| `test_capacity_uses_kb_route` | 库里有窗 → `explain` + `CONFLICT` + `check:source=kb` |
| `test_open_window_turns_into_clarification` | 库里 open → `clarify` + `unbound`，且**不得**出现"峰值 2" |
| `test_missing_section_falls_back_to_text_path` | 库里只有别的区段 → `check:source=text`，结论不变 |
| `test_no_store_keeps_old_behaviour` | 不传库 → 行为与 N13 前一致 |
| `test_gap_uses_kb_route` | 间隔题走 KB → `REFUTED`（此题曾被容量题截胡，是回归闸） |
| `test_kb_wins_over_conflicting_text` | 题面说交叠、库里说不交叠 → 以库为准（权威顺序是刻意的） |
| `test_text_without_section_stays_on_text_path` | 无区段 → 不碰 KB |

## 5 真实结果（本机实测，非估算）

| 项目 | 结果 |
|---|---|
| 全量 `pytest tests` | **1316 passed / 0 failed**（N13 为 1309，+7） |
| 9 个 bench runner | 全部 `exit=0` |
| `explain_runner` | **场景 9/9 通过**（原 8/8） |
| `check_runner` | B2 15/15；留出 8/8；KB 对照 3/3；端点探针 `NOT_APPLICABLE` |
| `numeric_runner` | B5 状态+数值+诊断 15/15；独立复算 **15/15**（修 KeyError 后仍是满分） |
| `property_runner` | 检验项 46，失败 0 |
| G2 三配置 | 覆盖率 56.67 / 50.00 / 36.67%，选择性风险 0.00 / 33.33 / 45.45%（未变动） |
| 本体漂移率 | **82.35%（14/17）**（未变动） |

三条路径的实测回答（同一句间隔题）：

| 输入 | 动作 | 判定 | 来源 |
|---|---|---|---|
| 不传库 | `explain` | `REFUTED` | `check:source=text` |
| 库里两窗相接（间隔 0 < 2） | `explain` | `REFUTED` | `check:source=kb` |
| 库里两窗留 2 空档 | `explain` | `ENTAILED` | `check:source=kb` |

## 6 已知限制

- 只按**区段**取窗：跨区段路径、同一区段多方向（上下行）未区分。
- `_GAP_RE` / `_CAP_RE` 仍是从题面抠数值；标准条款里的容量/间隔还没接进来自动取值。
- `Occupancy` 止端为字符串 `"open"` 时只判"不知道"，不做区间代数（如 `[10,open)` 与 `[20,30)` 必然交叠这类可推结论）。
- "谁先回答"按关键词判意图，属于启发式；`容量/间隔` 同句且都不带疑问词时仍可能选错。
- KB 命中以"该区段任意一条窗"为准，不校验窗是否属于题面提到的列车。

## 7 下一步建议

1. 把 `Occupancy` 接进规则体（需先解决"当前时刻"在规则语言里的绑定）。
2. 容量/间隔值改从国标条款抽取，替掉题面正则。
3. 用国标谓词重写 B3/B4 夹具，压降 82.35% 的漂移率。
