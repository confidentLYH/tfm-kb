# N16 设计：占用窗只留一份读取实现（决策 D-24）

> 一句话：N13 和 N15 各写了一遍"读 `Occupancy/4`"，两处对"非数值端点"各有各的判法。
> 这一单元把读取收进 `knowledge/windows.py`，检查层与投影层都只调它。

## 1 缺口

| 位置 | 何时写 | 自带的东西 |
|---|---|---|
| `check/kb.py::occupancy_windows` | N13 | `_num` 把非数值端点判成 `None`；只返回 `{列车: (起, 止)}`，**丢失"这窗是 open 还是 malformed"** |
| `knowledge/project.py` | N15 | 自带 `_num`，自己判 `malformed`/`open`，与上一处判定规则不同源 |

后果不是马上出错，而是**慢慢分叉**：哪天 `open` 的判定规则变（比如允许 `"until 20"`），
改一处忘另一处，两条路就开始对同一批事实给出不同答案。这个项目已经因为同类问题栽过一次（D-20）。

## 2 设计（决策 D-24：单一读取 + 状态外显）

新增 `src/tfm/knowledge/windows.py`：

| 名字 | 作用 |
|---|---|
| `Window(train, section, start, end, fact, state, args)` | 不可变记录；`state ∈ {ok, open, malformed}`，`usable` 只在 `ok` 时为真 |
| `read_windows(store, section=None, *, pred="Occupancy")` | 唯一读取实现，返回 `list[Window]` |
| `sections(store)` | 出现过占用窗的区段集合 |
| `occupancy_map(store, section)` | `{列车: (起, 止)}`，止端未知记 `None`（检查层要的形态） |

`check/kb.py` 的 `occupancy_windows` 保留为**转调**（不动既有调用方），`_precheck` 逻辑不变；
`project.py` 改为 `read_windows` 循环，按 `Window.state` 分支，不再自带解析。

`state` 的三种含义（报告里也印出来，避免读者误解）：

- `ok`：两端都是数值 → 可做区间算术、可投影；
- `open`：止端未知 → 检查层一律 `NOT_APPLICABLE`，投影层不派生；
- `malformed`：起端不是数值 → 同上不判，另记 `signature` 诊断。

## 3 测试（`tests/test_windows.py`，7 项）

| 测试 | 钉住什么 |
|---|---|
| `test_states_are_classified_once` | 四种窗的分类只此一处：ok/ok/open/malformed |
| `test_usable_only_when_both_ends_numeric` | `usable` 与 `state` 同步 |
| `test_section_filter_and_sections` | 区段过滤与区段枚举 |
| `test_three_arity_legacy_fact_is_ignored` | 历史三元 `Occupies(T,S,10)` 不猜、不补全 |
| `test_check_layer_and_projection_layer_read_the_same_windows` | 检查层字典 == 读取层，投影层处置与状态一一对应 |
| `test_window_is_frozen_and_self_describing` | `Window` 冻结（防中途改写）+ `as_dict()` 可落盘 |
| `test_no_second_window_parser_exists` | **静态闸门**：`kb.py` 里不再出现 `atom.args` 解析，`project.py` 走 `read_windows` |

## 4 真实结果

`bench/check_runner.py` 新增 §6「读窗一致性」探针，四类窗逐条对照：

| 列车 | 读取层状态 | 检查层读到 | 投影层处置 | 一致 |
|---|---|---|---|---|
| T1 | ok | [10.0, 20.0] | projected | ✅ |
| T2 | ok | [18.0, 23.0] | outside | ✅ |
| T3 | open | [12.0, None] | open | ✅ |
| T4 | malformed | [None, 30.0] | malformed | ✅ |

**逐窗一致 4/4**。

| 项目 | 结果 |
|---|---|
| 全量 `pytest tests` | **1335 passed / 0 failed**（N15 为 1328，+7） |
| 9 个 bench runner | 全部 `exit=0` |
| `check_runner` | B2 15/15；留出 8/8；KB 对照 3/3；端点探针 `NOT_APPLICABLE`；投影探针 5 行；读窗一致 4/4 |
| `explain_runner` / `numeric_runner` / `property_runner` | 9/9；15/15 + 独立复算 15/15；46 项 0 失败 |
| G2 三配置 / 漂移率 | 56.67 / 50.00 / 36.67 %、82.35%（未变动） |

## 5 已知限制

- 读取仍是**全表扫描**：`read_windows` 遍历所有事实按谓词过滤，没有按谓词建索引；事实量大时要索引。
- 同列车多窗只保留最后一条（`occupancy_map` 的旧约定），**没有合并分段占用**；
  一辆车在同一区段分两段占用会被压成一段，这是已知的失真点。
- `malformed` 的窗只记诊断、不进任何计算——系统会答"不知道"，但不会提示"数据有错要修"。
- 只统一了"读窗"，容量/间隔的区间算术仍分在 `check/core.py`（文本路径）与 `check/kb.py`（KB 路径）两处；
  两者共用 `_overlaps`/`_peak`/`EPS`，但入口两份。

## 6 下一步建议

1. 同列车多段占用：把 `{列车: 窗}` 改成 `{列车: [窗…]}`，容量/间隔按段算（当前是压成一段）。
2. 给 `FactStore` 加按谓词索引，替掉全表扫描。
3. 标准条款抽值：容量/间隔/进路锁闭时长从 T/ITS 0293 抽成事实，替掉题面正则。
