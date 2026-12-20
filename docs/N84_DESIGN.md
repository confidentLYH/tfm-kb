# N84 设计：计算题也能接追问、缺参数能补一格

- 决策：D-99
- 契约版本：1.4（不变；`compute` 盒子字段不变，只在 `inputs.missing` 里多写缺项）
- 触发：N83 汇报里列的遗留短板①「计算题不接追问」

## 1 问题

N82 的承接（`src/tfm/nlu/followup.py`）只认判定题的**规范句**（`detail.nlu.canonical`），
计算题（行程时间 / 平均速度 / 每小时能力 / 区间重叠 / 通行能力 / 单位换算）没有这个字段，
所以：

```
> 120 km 跑 80 km/h 要多久
答：… 90 分钟
> 换成 100 km/h 呢
答：（落兜底）这句我没读准
```

另一头：计算题缺参数时（`距离 120 公里，要跑多久`）系统只回一句 `clarify`
「还差速度」，但这个 clarify 的 `clarify` 列表是空的（缺项在 `compute.inputs.missing`），
交互层挂不上 `ClarifySession`——用户下一句 `80 km/h` 也没人接。

## 2 改法

### 2.1 `followup.py` 认计算题

- `Turn` 加 `task: str = ""`、`is_compute`、`labels`（从上一轮响应的 `compute.task / inputs` 读）。
- `remember()`：`nlu.canonical` 为空时走 `_compute_turn()`——把上一问记成 `Turn(task=…)` 并带上原始题面。
- `plan()`：`_is_why` 之后，若 `turn.is_compute` 走 `_plan_compute()`：
  - 从这句话里抽「新数值 + 单位」（速度 / 距离 / 时间 / 通行能力 / 窗），按任务只认**能换的那几格**：
    | 任务 | 能换 |
    |---|---|
    | `travel_time` | 距离、速度 |
    | `speed_from_time` | 距离、用时 |
    | `headway_capacity` | 最小间隔 |
    | `capacity_demand` | 通行能力、需求 |
    | `interval_overlap` | 某条车的窗（必须带车次：`T2 改成 [0,5)`） |
  - 换法：把原问句里对应的旧数值/旧窗**定点替换**，其余照抄，得到 `plan.question`，
    再交回同一条管线 `ask_json`——与判定题承接完全同构。
  - 换不了（`如果 2 小时跑完呢` 之于 `travel_time`——问的是用时，可这个任务只认距离和速度）
    → `compute_need` / `compute_unsupported` 说明，不落兜底、不冒充判定（`mode=followup`、`verdict=None`）。
  - `_is_rewrite_sentence()`：剥掉「换成 100 km/h」里的数值后，剩下的必须是改写线索词
    （换成/改成/改为/如果/要是/假设…）或句末「呢」；否则「120 km 跑完，平均速度是多少？」
    这种**完整新问题**只是恰好含一个距离数，不能被误当承接（实测踩过）。

### 2.2 单位与容差（`numeric/tasks.py`）

- `_SPEED_RE` 补中文速度单位：`千米每小时 / 公里每小时 / 千米每时 / 公里每时`；
  距离正则「120 公里」与速度「80 公里每小时」重叠时按「后面跟『每小时/每时』就不是距离」处理。
- 修 `verify` 的 `headway_capacity` 复算容差：原 `1e-9` 下 4 分钟 → `15 × 0.066667 = 1.000005`
  被判超发，高 60 分钟内多个间隔都退澄清；改 `tol = max(1e-9, (n+1) × 5.1e-7)`。
- `_p_travel_time` 只给距离时返回 `missing=["速度"]`；`_p_speed_from_time` 缺距离/缺用时补 `missing`。
- `speed_from_time` 的平均速度是 `距离 ÷ 用时`，单位小时/分钟换算表补齐。

### 2.3 缺参数补数（新文件 `src/tfm/nlu/need.py`）

- `MissingNeed.from_response(out, store)`：计算题 clarify（`clarify` 列表为空、缺项写在
  `compute.inputs.missing`）挂上这个对象而不是 `ClarifySession`（以前会挂空会话，`supply()` 抛 `ValueError`）。
- `supply(line)`：只认「带单位的数」（`80 km/h`、`2 小时`、`100 公里每小时`）；
  **裸数「80」拒收**（`SupplyRejected`，hint 要求带单位——120 可能是米也可能是公里）。
- 收下后把「80 km/h」拼回原问句末尾再 `ask_json`；仍缺 → 会话更新为新 pending。

## 3 不做的

- 不做「把一句话里的数都抽出来重新组题」的通用改写；只做定点替换 + 原管线重判。
- 不给裸数猜单位。
- 没有新增计算任务；`_TASK_PARAMS` 只覆盖可改写的 5 个任务（`milp_order / unit_convert / sum / under_specified / none` 不接改数）。

## 4 自检

- `tests/test_n84.py`：34 项（行程时间换速度/距离、`unsupported` 不落兜底、承接后 why、
  平均速度/间隔/通行能力/重叠换数与带车次、中文单位、缺速度/缺用时补数、裸数拒收、1–60 分钟参数化取 16 个）。
- `tests/test_n82.py` 改 1 条：原「计算题不产生上下文」用的句子因补了中文单位后变成可算，
  改为「计算题**缺参数产生的澄清**不产生上下文」。
- 与 N85 一起全量 `2842 passed / 0 failed`。