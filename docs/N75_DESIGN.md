# N75（D-90）设计说明：数值答案的「可复算卡」

> 上一轮（N74）让「X 是什么」有了出口。这一轮补的是另一类问题的**可信度出口**：
> 数值答案给了一个数，凭什么让人相信这个数？

## 1 诊断：`2/2 项通过` 是一句话，不是一个可操作的东西

数值题的正文已经写着「独立复算：2/2 项通过」。对人不算少，但存在三个问题：

1. **上游拿不走。** 大模型读到这句只能复述；它没法把「用了 1800 和 1950」这件事单独取出来去拼别的话。
2. **没法复核。** 用户想自己验一遍，得先读懂中文，再猜代码里怎么算的。
3. **等级没说。** 「复算通过」到底算 A 级还是 B 级？没有字段，就等于没有承诺。

## 2 决策：把同一次计算的「材料」摊成一张卡

关键取舍：**卡不重算、不改写、不新增字段。**

卡里的每个数字都出自 `solve()` 落盘的那份 `proof`；`checks` 直接搬 `verify()`（另一条代码路径）的结果。
如果卡另算一遍，它就会变成第三个真相来源——这与整套系统的原则相悖。

卡的字段（固定，便于按 key 取用）：

| 字段 | 含义 | 来源 |
|---|---|---|
| `task` / `task_cn` | 任务类型（机器名 / 中文名） | `NumericResult.task` |
| `status` | 三值结论，**原样给**，含 `NOT_APPLICABLE` | `NumericResult.status` |
| `value` | 数值结果 | `NumericResult.value` |
| `inputs` | 用了哪些数 | `NumericResult.proof` |
| `formula` | 怎么算的（可检验的算式，不是"系统计算得到"） | 静态表 `FORMULA` |
| `checks[]` | 逐项复算结果（`name` / `ok` / `detail`） | `verify(res)` |
| `passed` / `n_checks` / `all_passed` | 复算通过数 | 由 `checks` 汇总 |
| `reproduce` | 能直接粘进终端的复跑命令 | 题面回填 |
| `grade` | `B`（可复算）/ `D`（没算成） | `_is_recomputable()` |

命令行入口：`python -m tfm.numeric.card "题面"`，输出同一张卡的 JSON。

## 3 一个必须守住的细节：缺口不能标成 B

`verify()` 对「确实缺参数」也会返回全过——因为它核的是"拒答有没有把缺的项列清"，不是"数算对了"。

如果直接用 `all(c.ok)` 定等级，`某区段通行能力 1800 veh/h，超出多少？`（只给能力、没给需求）
会被标成 **B 级可复算**。这就是把「我不知道」说成「我算准了」——整套系统里最不能犯的错。

因此加了 `_is_recomputable()`：`task in (none, under_specified)` 或 `status == NOT_APPLICABLE`
一律判 **D**。测试里专门有一条守这个：

```python
def test_非数值任务给_D_级而不是编一个数():
    box = card("交通是什么")
    assert box["task"] == "none" and box["grade"] == "D" and box["value"] is None
```

## 4 接入

- `_answer_numeric` → 搬到 `explain/numeric_route.py`（`answer.py` 已顶到 800 行护栏，拆的是拼装不是算术）。
- 三条出口都改标 `mode="compute"`：`clarify` / `explain` / `refuse`；等级 `D` / `B` / `D`。
- 卡挂在 `Answer.detail["compute"]`，契约 1.2 → 1.3 新增顶层 `compute`（非计算题为 `None`）。
- `caveats` 新增一条 B 级说明：**复算覆盖算式与单位，不覆盖「该不该用这个口径」**。

## 5 实测

```
问：某区段通行能力 1800 veh/h，需求 1950 veh/h。超出多少？
   explain / mode=compute / grade=B / route=numeric / verdict=REFUTED
   任务：通行能力与需求比较。结论：可证不成立，数值 150。
   独立复算：2/2 项通过。
   ——卡——
   输入：{"capacity": 1800.0, "demand": 1950.0}
   公式：差额 = 需求 − 能力；差额 > 0 记「不成立」，否则记「成立」并给余量
   [OK] 状态与差值同号  over=150 status=REFUTED
   [OK] 超出量可重算  150 vs 150
   复跑：python -m tfm.numeric.card "…"
```

## 6 已知边界（接 HANDOFF §7 第 48 条）

- 只覆盖五类题型：能力/需求比、单位换算、同单位求和、单线顺序占用最小延误（≤8 列车枚举）、缺参数澄清。
- 不建优化模型、不做全线排图、不处理概率。
- 复算覆盖**算式与单位**，不覆盖**口径选择**——「需求该取高峰还是全天」是人的判断，卡里不会替你选。
