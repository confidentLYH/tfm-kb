# N15 设计：时点投影——让规则真正吃上占用窗（决策 D-23）

> 一句话：`Occupancy/4` 是区间事实，规则语言里没有区间算术。所以"给规则加当前时刻"
> 不是往规则里塞算术，而是**在进推理前把窗按 `as_of` 投影成 `Occupies/2` 时点态**。

## 1 缺口

N12 定下 D-21：`Occupies(Train,Track)` 时点态、`Occupancy(Train,Track,Float,String)` 占用窗。
N13 让检查器读窗，N14 让 `explain.answer` 优先读窗。但**规则体一条都没用上窗**——
规则头 `Occupies(t, tr)` 只能被时点事实匹配，而库里只有区间事实，于是：

- 有窗、有规则，规则依然不触发；
- 想让它触发就得把窗"拍平"成时点态，但规则里没有"当前时刻"这个东西可拍。

这就是 N12 留下的"`Occupancy` 未进规则体"。本轮把它补上，并且明确：
**绑定发生在投影层（Python），不在规则语言里**。理由很简单——规则语言是声明式的，
往里加时钟变量会立刻需要区间代数、时区、粒度语义，收益远小于风险。

## 2 设计（决策 D-23：投影而非改写）

新增 `src/tfm/knowledge/project.py`：

| 函数 | 作用 |
|---|---|
| `project_occupancy(store, as_of, *, pred_in="Occupancy", pred_out="Occupies")` | 返回 `Projection(store, rows, diagnostics, derived)`；`store` 是**副本** |

三条铁律（写进 docstring，测试逐条钉住）：

1. **半开区间** `From ≤ as_of < To`。右端相等不算占用——与 N13 的 `_overlaps` 同一约定，不另立标准。
2. **止端未知不投影**。`"open"` → 不派生任何事实 + 诊断 `unbound`。宁可少一条事实让系统答"不知道"，
   也不能把它当"占用到永远"从而凭空证明结论。
3. **不改写知识库**。投影写进 `store.snapshot()` 副本；派生事实带
   `kind="derived"`、`source="projection"`、`evidence="Occupancy(...) @ as_of=15"`、`t_valid=(from,to)`，
   可回溯到具体哪条窗。

第四条是**默认关闭**：不给 `as_of` 就不投影。没有"当前时刻"的默认值——默认时刻是最容易
把"不知道"伪装成"知道"的地方。

接入点：`Gate.__init__(..., project: bool = True)`；`Gate._view(as_of, agent)` 里先投影再裁剪，
投影明细挂在 `Gate.last_projection`（`None` 表示这次没用投影），供审计与报告读取。
`project=False` 保留给对照实验。

## 3 实测（本机，非估算）

`examples/04_temporal_projection.py` 的真实输出（同一条 `Occupancy(T1, Section_BC, 10, 20)`）：

| as_of | 窗处置 | 派生事实 | 判定 |
|---|---|---|---|
| 9.0 | `outside` | 0 | `UNKNOWN` |
| 10.0 | `projected` | 1 | `ENTAILED` |
| 15.0 | `projected` | 1 | `ENTAILED` |
| 19.999 | `projected` | 1 | `ENTAILED` |
| 20.0 | `outside` | 0 | `UNKNOWN` |
| 不给 `as_of` | 未投影 | 0 | `UNKNOWN` |

止端 `"open"` 的窗（`Occupancy(T2, Section_XY, 12, "open")`）：判定 `UNKNOWN`，诊断 `('unbound',)`。

注意这里的 `ENTAILED` **不是**投影函数自己说的，而是 `Busy(Section_BC) :- Occupies(t, s)`
这条规则被派生事实触发后 `prove` 得出的——这正是本轮要证明的"规则真的吃上了库"。

## 4 测试（`tests/test_project.py`，12 项）

| 测试 | 钉住什么 |
|---|---|
| `test_projects_window_containing_as_of` | 窗内投影出 `Occupies` |
| `test_half_open_left_inclusive` | `as_of == From` 算占用 |
| `test_half_open_right_exclusive` | `as_of == To` 不算占用 |
| `test_open_end_never_projected` | open 不派生 + 诊断 `unbound` |
| `test_projection_does_not_mutate_store` | 原库条数不变、无 `Occupies` 写入 |
| `test_derived_fact_is_marked_and_traceable` | `kind/source/evidence/t_valid` 齐全 |
| `test_existing_point_fact_is_not_duplicated` | 库里已有同名时点事实 → `dup`，不重复派生 |
| `test_malformed_start_is_reported_not_raised` | 起端非数值 → `malformed`，不抛异常 |
| `test_gate_entails_only_inside_window` | 规则层：9 → UNKNOWN、15 → ENTAILED、20 → UNKNOWN |
| `test_gate_without_as_of_does_not_project` | 无 `as_of` → `last_projection is None` |
| `test_gate_projection_can_be_switched_off` | `project=False` → 15.0 也 UNKNOWN |
| `test_open_window_leaves_gate_unknown_with_diagnostic` | open 窗查询 → UNKNOWN + `unbound` |

`bench/check_runner.py` 新增 §5「时间投影探针」（`run_projection_probe`），
`outputs/n8_report.md` 与 `n8_detail.json` 的 `projection_probe` 为载体。

## 5 真实结果总账

| 项目 | 结果 |
|---|---|
| 全量 `pytest tests` | **1328 passed / 0 failed**（N14 为 1316，+12） |
| 9 个 bench runner | 全部 `exit=0` |
| `check_runner` | B2 15/15；留出 8/8；KB 对照 3/3；端点探针 `NOT_APPLICABLE`；投影探针 5 行如上表 |
| `explain_runner` | 场景 9/9 |
| `numeric_runner` | 状态+数值+诊断 15/15；独立复算 15/15 |
| `property_runner` | 检验项 46，失败 0 |
| G2 三配置 | 56.67 / 50.00 / 36.67 %；选择性风险 0.00 / 33.33 / 45.45%（未变动） |
| 本体漂移率 | 82.35%（14/17）（未变动） |

## 6 已知限制

- 投影只是"某一时刻的快照"，**没有做时序推理**：不能回答"10 到 30 之间是否一直有占用"。
- 不处理周期占用（如按运行图每天重复的占用窗）。
- `Occupancy` 的起止是裸浮点（分钟），没有时区/日历语义，跨日需要调用方自己换算。
- 只投影 `Occupancy/4` 一个谓词；别的区间型事实（如限速生效时段）未纳入统一投影框架。
- 投影对**每次判定**重算一遍（复制库 + 扫 4 元事实）。当前规模无感，事实到 10 万条级需要缓存或增量。

## 7 下一步建议

1. 让容量/间隔检查也走同一套投影（现在两条路径各读各的窗，虽结论一致但存在两处实现）。
2. 时序问题：`总是/存在` 这类跨时刻查询需要区间代数，不能靠单点投影拼。
3. 标准条款抽值：容量、间隔、进路锁闭时长从 T/ITS 0293 文本抽成事实，替掉题面正则。
