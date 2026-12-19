# N17 设计：同车多段按段算（决策 D-25）

> 一句话：`occupancy_map` 把同一列车在同一区段的多段占用**压成最后一条**。于是
> `T1 [10,20)` + `T1 [15,25)`、容量 1 的场景会被算成峰值 1 并判「够用」。
> 这不是"保守地答不知道"，而是**确定地给错答案**——本单元修的就是它。

## 1 缺口（会产出错答案的那一类）

旧数据通路：`read_windows` → `occupancy_map`（`{列车: (起, 止)}`）→ `_overlaps`/`_peak`。

`occupancy_map` 用字典存，同名键后写覆盖前写。一列车在同一区段分两段作业
（真实场景：调车、折返、分段封锁）时：

| 事实 | `occupancy_map` 得到 | 峰值 | 判定 | 正确应为 |
|---|---|---|---|---|
| `T1[10,20)`、`T1[15,25)`、容量 1 | `T1: (15,25)` | 1 | `ENTAILED`（够用） | 峰值 2、`CONFLICT` |

更要紧的是：这个错答案**看起来很有底气**（有峰值、有区间、有证明），比 `UNKNOWN` 更难被发现。

## 2 设计（决策 D-25）

`tfm.knowledge.windows` 新增两个入口，`occupancy_map` 降为"存在性查询专用"：

| 名字 | 语义 |
|---|---|
| `windows_by_train(store, section)` | `{列车: [窗…]}`，**保留多段** |
| `segments(store, section)` | `list[Segment(label, train, section, start, end, fact)]`，只收两端都是数的窗；同车多段编号 `T1#1`、`T1#2` |

`check/kb.py` 的两条检查改成按段算：

- `_precheck` 返回**段列表**（不是"一车一条窗"）；少于 2 段、端点未知仍 `NOT_APPLICABLE`。
- `check_capacity_kb`：`iv = {段标签: (起, 止)}`，`_peak` 数**段**。证明里带 `segments` 全量明细。
- `check_gap_kb`：全体段按起点排序，**只比较不同列车的相邻段**（`a.train == b.train` 跳过），
  并把 `compared` 记成"实际比较的对数"。

### 2.1 为什么同车分段不计间隔违规

间隔约束的物理含义是"两列车别挨太近"。一列车 `[10,20)` 与 `[20,30)` 是连续作业，
把它判成"间隔不足 2"会产生大量假报警（每辆多段作业的车都会中招）。
这条是**语义约定**，不是实现取巧——所以单独写成 D-25 并进测试与报告，便于以后被质疑时能查到依据。

### 2.2 证明里的标识变了

`violations` 由 `["T1","T2",0.0,2.0]` 变成 `["T1#1","T2#1",0.0,2.0]`：单段时标签就是 `T1#1`。
这是对外可见的契约变化，`tests/test_check_kb.py` 已同步。

## 3 测试（`tests/test_multi_segment.py`，11 项）

| 测试 | 钉住什么 |
|---|---|
| `test_multi_segment_windows_are_preserved` | 读取层不丢段 |
| `test_segments_get_unique_labels` | 段标签唯一（`T1#1`/`T1#2`/`T2#1`） |
| `test_open_and_malformed_are_not_segments` | 不可算的窗既不进段，也不消失 |
| `test_same_train_two_segments_peak_is_two` | **核心回归**：同车交叠 → 峰值 2 → `CONFLICT` |
| `test_same_train_disjoint_segments_do_not_conflict` | 同车相接（半开区间）→ 峰值 1 |
| `test_cross_train_overlap_still_detected` | 跨车交叠照旧检出 |
| `test_single_segment_keeps_old_behaviour` | 单段行为与 N16 一致（无回归） |
| `test_same_train_adjacent_segments_are_not_gap_violations` | D-25：同车不计间隔违规，`compared=0` |
| `test_cross_train_gap_violation_still_detected` | 跨车间隔 0.5 < 2 → `REFUTED` |
| `test_multi_segment_mixed_trains` | 混编时只在 `T1#2` 与 `T2#1` 之间比较 |
| `test_projection_sees_each_segment` | 投影层同样按段处理（15 → 第 1 段，25 → 第 2 段） |

## 4 真实结果

`bench/check_runner.py` 新增 §7「同车多段」探针：

| 情形 | 判定 | 明细 | 期望 | 结论 |
|---|---|---|---|---|
| 同车两段交叠，容量 1 | `CONFLICT` | peak=2 | CONFLICT / peak=2 | ✅ |
| 同车两段相接，容量 1 | `ENTAILED` | peak=1 | ENTAILED / peak=1 | ✅ |
| 同车分段间隔 0，要求 2 | `ENTAILED` | compared=0 | ENTAILED / 不比较同车 | ✅ |
| 混编：`T1#2 → T2#1` 间隔 1 < 2 | `REFUTED` | compared=1 | REFUTED / 比 1 对 | ✅ |

**符合预期 4/4**。

| 项目 | 结果 |
|---|---|
| 全量 `pytest tests` | **1346 passed / 0 failed**（N16 为 1335，+11） |
| 9 个 bench runner | 全部 `exit=0` |
| `check_runner` | B2 15/15；留出 8/8；KB 对照 3/3；端点探针 `NOT_APPLICABLE`；投影 5 行；读窗一致 4/4；多段 4/4 |
| `explain_runner` / `numeric_runner` / `property_runner` | 9/9；15/15 + 独立复算 15/15；46 项 0 失败 |
| G2 三配置 / 漂移率 | 56.67 / 50.00 / 36.67 %、82.35%（未变动） |

## 5 已知限制

- 段标签依赖库内顺序（同车第几条窗），事实库重排会让标签变化；标签只用于证明展示，不参与判定。
- 间隔只在**排序相邻**的段之间比较；若三段互相嵌套（`[10,30)`、`[12,14)`、`[16,18)`），
  只会比较 `10-30` 与 `12-14`、`12-14` 与 `16-18`，不会比较 `10-30` 与 `16-18`——
  严格做法应比较所有跨车对。这是当前已知的近似。
- 未区分上下行/方向：同一区段双向占用会算成同区段竞争。
- 容量仍是整数参数（`capacity: int`），没有从标准条款取值。

## 6 下一步建议

1. 间隔检查改成"所有跨车对"而不是"排序相邻对"，消掉嵌套时漏比较的近似。
2. 给占用窗加方向（上行/下行），容量按方向分别算。
3. 标准条款抽值：容量、间隔、锁闭时长从 T/ITS 0293 文本抽成事实。
