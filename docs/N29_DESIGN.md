# N29 设计：按时刻配速（决策 D-37）

## 1 问题：同一句问话，答案取决于"它现在在哪一段"，而代码不知道"哪一段"

N28 把限速接进了知识库，但定位区段的方式是**把该列车占过的所有段都算上，再取最严**。
这在"一列车一天跑很多段"的库上会系统性地判错：

| 事实 | 值 |
|---|---|
| `Occupancy(T1, Section_BC, 10, 20)` | T1 在 10–20 时跑 BC 段 |
| `Occupancy(T1, Section_XY, 20, 30)` | T1 在 20–30 时跑 XY 段 |
| `SectionSpeedLimit(Section_BC, 120)` / `(Section_XY, 80)` | BC 限 120，XY 限 80 |
| `HasTrainSpeed(T1, 100)` | 车速 100 |

问"T1 速度 100，是否超速？"——N28 的回答是 **REFUTED（超速）**，依据是 XY 段的 80。
可如果问的是 15 时，车根本还在 BC 段，那段限速与它无关。**这是把"别处的约束"当成"此处的约束"**，
和 N26 修的"限速挂错主体"是同一类错误，只是发生在时间维度上。

## 2 决策 D-37：给了时刻，就只在那一时刻所在的区段里取限速

| 情形 | 行为 |
|---|---|
| 调用方显式给 `section` | 只用它，不看窗（显式最强） |
| 给 `as_of` 且库里有该车的 `Occupancy/4` 窗 | 用覆盖 `as_of` 的窗定段；一窗一段；多窗并存取最严并说明"同刻多段" |
| 给 `as_of` 但库里有窗、没有一个覆盖 `as_of` | `NOT_APPLICABLE` + `("time",)`：那一刻不在轨道上，超速命题不成立 |
| 给 `as_of` 但库里根本没有窗 | 退回 `Occupies/2` 点态（老库、单帧数据） |
| 不给 `as_of` | 沿用 N28 的保守口径：全部占用段取最严 |

半开区间 `[start, end)`：`end` 属于下一段。这不是随手定的——`Occupancy` 的语义是"从 start 到 end 占用"，
端点相接时若两边都算，交接瞬间同时占两段，会凭空造出"同刻多段"。

`end` 为非数值（`None` 或符号）时按"到未来"处理：宁可认为还在段内（于是可能判超速），
也不能因为端点写不出来就假装它已经出段（那会静默放过一次超速）。

## 3 `as_of` 同时是**可见性**开关，不只是一个定位参数

`check_speed_kb(..., as_of=…)` 一进来就先做 `knowledge_view(store, agent=…, as_of=…)`：

- 那时**还没获知**的限速不可见 → 不能用未来的限速判过去的时刻；
- 那时**已过期**（`t_valid` 不含 `as_of`）的限速不可见；
- 越权（`agent` 不匹配）的事实不可见。

三条都落到同一个结果："这一刻看不到这条限速"，因此走缺限速分支。
这一步是 N15 的投影、N27 的封闭在超速链路里的汇合点，不是新造机制。

## 4 顺手修的两处不一致（都是"两种占用形态只认一种"）

N12/D-21 把占用拆成了 `Occupies/2`（时点态）与 `Occupancy/4`（区间态）。N29 用上窗之后暴露两处：

| 位置 | 症状 | 处理 |
|---|---|---|
| `sections_of` | 只读 `Occupies/2`；库里只有窗时被判"不占任何段"，于是"多段取严"整条路失效（实测：无 `as_of` 时直接答"缺限速"） | 两种形态都读，去重保序 |
| `closure.closed_predicates` | 校验"该车是否占用该段"时只读 `Occupies/2`；只有窗时封闭声明被判"不适用"，`LimitsClosed` 白声明 | 占用集合并入 `Occupancy/4` 的 `(车, 段)` |

第二处是真 bug，由新测试 `test_closure_still_works_with_time` 抓出——**如果只写正向用例就漏了**。

## 5 实测

新增 `tests/test_speed_time.py` 13 项，全量 **1453 passed / 0 failed**（N28 为 1440，+13）。

| 验的什么 | 结果 |
|---|---|
| 同一问句 15 时 / 25 时 / 5 时 / 不给时刻 | ENTAILED(120) / REFUTED(80) / NOT_APPLICABLE(`time`) / REFUTED(80，保守) |
| 半开区间 | `sections_at(20)` 只给 XY |
| `end=None` 开区间 | 覆盖 999 |
| 无窗退回点态 | `sections_source="occupies"` |
| 限速 30 时才获知，问 15 时 | `unbound`，不是 REFUTED；问 35 时 → REFUTED |
| 限速有效期 `[0,20)`，问 25 时 | `unbound`（过期不可见） |
| 速度 30 时才获知，问 15 时 | `unbound`，"缺列车速度" |
| 封闭 + 时刻 | `proof["closed"] is True` |
| 端到端 `answer(..., as_of=)` | 15 时 ENTAILED、25 时 REFUTED、不给时刻 REFUTED |

回归：G2 三配置逐位不变（56.67% / 50.00% / 36.67%，FAR 0/18，FRR 0/27，UNKNOWN 18/18），
`explain` 场景 11/11，`check` 各档不变。这是**预期内的不变**：G2 与 check 夹具里没有一条占用窗，
`as_of` 只在新路径上生效。

## 6 已知限制（别把 N29 当成"时序推理做完了"）

1. **自然语言里的时刻还没被解析**。`explain` 只在调用方显式传 `as_of` 时走这条路；用户说"15 时"仍走不到。
2. **只认数值端点**。`Occupancy` 的端点若写成符号/表达式，一律按"到未来"处理，没有真正的时间求解。
3. **速度仍是单值**。没有"某段内速度随时间变化"的表达，`HasTrainSpeed` 也不带有效期。
4. **同刻多段按取严处理**，这是数据异常还是允许的过渡态，尚未与数据方确认；写进 `proof["sections"]` 以便事后审计。
5. **封闭声明仍在区段粒度**，没细化到里程点，因此"某段中间某点限速不同"表达不了。

## 7 不能说的话

- ❌ "时序推理已实现"。只是"按给定时刻定位区段"，时刻从哪来（问题 1）没解决。
- ❌ "多段占用问题已解决"。默认（不给时刻）仍是保守取严，这是有意的取舍，不是修复。
- ❌ "准确率提升了"。G2 一个判定都没变——没有样本用得上 `as_of`，所以不能声称任何指标改善。
- ❌ "占用形态问题已彻底统一"。只修了 `sections_of` 与 `closure` 两处；其他读 `Occupies` 的地方未逐一排查。

## 8 文件

| 文件 | 改动 |
|---|---|
| `src/tfm/check/speed.py` | `OCCUPANCY_PRED`、`sections_at`、`sections_of` 双形态、`check_speed_kb(as_of, agent)`、`time` 码、`proof` 增 `as_of/sections/sections_source` |
| `src/tfm/explain/answer.py` | `_kb_check` / `_kb_speed` / `_answer_check` / `answer` 全线透传 `as_of`、`agent` |
| `src/tfm/knowledge/closure.py` | 占用校验并入 `Occupancy/4`（bug fix） |
| `tests/test_speed_time.py` | 新增 13 项 |
| `examples/07_speed_by_time.py` | 同一问句四个时刻对照 |
