# N25 设计：合并重名（决策 D-33）

## 1 问题：一个概念，两个名字

| 位置 | 用的名字 |
|---|---|
| 编译器（`compile/compiler.py:186`） | `HasTrainSpeed(T1, 132)` |
| 夹具本体与规则（`bench/gate_runner.py` 的 `SRC_SPEED`/`SRC_COMPLIANT`） | `Speed(Train, Float)` / `rule SpeedWarning(t) :- Speed(t, s), …` |
| `bench/property_runner.py`、`tests/test_gate.py`、`tests/test_theory.py`、`tests/test_n3_view.py` | `Speed(…)` |

这不是"风格不统一"，而是 **D-20 同类的隐患**：只要有人把编译产物喂给按 `Speed` 写的规则，
规则头就匹配不上，系统对一切查询答"未知"，而单点测试全绿——正是 N12 那个"一整轮没被发现"的形态。

`tests/test_chain.py` 当初为了绕开这个问题，专门在自己的 `SRC` 里把属性谓词换成
`HasTrainSpeed`（注释写着"这样这条链才有意义"）。也就是说：**链路测试能过，是因为它躲开了不一致**，
而不是因为不一致被修了。这次把它修掉。

## 2 决策 D-33

全库统一为编译器已在用的标准名 `HasTrainSpeed`（0293.1 §6.2 L506：`HasTrainSpeed(x,speed)`）。
`Speed` 这个本地名彻底消失。

改法：正则 `(?<!HasTrain)\bSpeed\(` → `HasTrainSpeed(`，只替换"名字 + 左括号"的调用形态，
不会误伤 `SpeedWarning(`，也不会把已经是 `HasTrainSpeed(` 的地方改成 `HasTrainSpeedHasTrainSpeed(`。

影响面（实测 46 处）：

| 文件 | 处数 |
|---|---|
| `tests/test_gate.py` | 23 |
| `bench/gate_runner.py` | 9 |
| `tests/test_theory.py` | 7 |
| `tests/test_n3_view.py` | 4 |
| `bench/property_runner.py` | 3 |

未改：实体名与题面文本（`T1`、`Section_BC`、中文句子），`SpeedWarning` 结论谓词名（它是另一个概念）。

## 3 防退回

新增 `test_no_legacy_speed_alias_left_in_code`：扫 `bench/ tests/ examples/` 全部 `.py`，
出现"旧名 + 左括号"就红。写这条时踩过一个坑：测试文件自己若含该字面量会自我命中，
所以模式用字符串拼接构造、docstring 里也不写那个字面量。

## 4 真实结果

| 指标 | N24 后 | N25 后 |
|---|---|---|
| 本地谓词数 | 17 | **16** |
| `same` | 4 | 4 |
| `rename` | 1 | **0** |
| `partial` | 2 | 2 |
| `absent` | 10 | 10 |
| 原始口径漂移率 | 76.47%（13/17） | **75.00%（12/16）** |
| 严格口径漂移率 | 70.59%（12/17） | **75.00%（12/16）** |
| 宽松口径漂移率 | 58.82%（10/17） | **62.50%（10/16）** |

**注意：严格口径和宽松口径都变差了。** 原因是那条重名在严格口径里本来算作一次"可无损改名"
的红利（5/17 已对齐），合并后红利率与分母一起消失（4/16）。宽松口径同理（7/17 → 6/16）。

这个结果是真话，也说明一件事：**"漂移率"这个指标同时受"重名"和"谓词总数"影响，
不能当唯一目标函数**。要不要合并只能看语义（一个概念该只有一个名字），不能看这个数涨跌。
如果有人拿"漂移率必须单调下降"来要求，那是在为指标改设计，方向反了。

## 5 零行为变化（逐条实测）

| 判据 | 实测 |
|---|---|
| 冻结样本哈希 | `input` / `gold` 与 `FROZEN.json` 逐位一致 |
| G2 三配置 | 56.67% / 50.00% / 36.67%，FAR 0/18、FRR 0/27、UNKNOWN 18/18，全同 |
| 编译产物 | 仍是 `HasTrainSpeed(T1, 132)`（一个字没变） |
| 全量测试 | **1405 passed / 0 failed**（N24 为 1404，+1 为防退回闸） |
| 9 runner + 4 示例 | 全 OK；`check` B2 15/15、场景 11/11、阈值 8/8、方向 6/6 未回退 |

## 6 已知限制

1. 变量名/局部标识符里还有 `speed`（如 `compile/compiler.py` 的局部变量），那是代码变量，不是本体谓词，未改。
2. 文档（N11–N24 各设计文档）里的历史数字与旧名保留原样——那是各单元当时的真实状态，不宜回改。
3. `Limit` 的主体不一致仍未解决：`gate_runner` 用 `Limit(Track,…)`、`n6_scenarios`/`property_runner`
   用 `Limit(Train,…)`、标准 `HasSpeedLimit` 主体是"位置"。这属于"要改语义"，不是"改名字"，
   必须先把"限速挂在谁身上"定下来，不能顺手改。
