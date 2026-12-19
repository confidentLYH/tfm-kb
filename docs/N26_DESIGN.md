# N26 设计：限速主体拆分（决策 D-34）

## 1 问题：一个名字，两个主体

`Limit` 在本项目里同时表示两件事：

| 用法 | 主体 | 谁在写 |
|---|---|---|
| 「这个区段限 120」 | 区段/位置 | 夹具规则头 `rule SpeedWarning(t) :- HasTrainSpeed(t,s), Occupies(t,tr), Limit(tr,l), s > l` |
| 「这趟车限 120」 | 列车 | 编译器 `_p_over_speed` / `_p_speed`（题面只给了列车，没给位置） |

后果不是"不够优雅"，而是**规则静默不触发**——与 D-20（`Occupies` 元数不一致）、
D-33（`Speed` / `HasTrainSpeed` 重名）同一类。实测（临时探针脚本，用后即删）：

```
问：T1 速度 132 km/h，限速 120 km/h，是否超速？
编译事实：['HasTrainSpeed(T1, 132)', 'Limit(T1, 120)']
规则头：Limit(tr, l)   ← 按区段匹配
结论：UNKNOWN，code=evidence
把同一事实改成 Limit(Section_BC, 120) → 立刻推出 SpeedWarning(T1)
```

也就是说：**最典型的超速问句推不出任何结论**。而 G2 的 B4-05 一直全绿，是因为夹具自己造的
就是区段级事实——从没走过「编译产物 → 规则」这条路。这与 N12/N25 的教训完全一致：
单点测试全绿不等于链路通。

## 2 决策 D-34

按主体拆成两个谓词：

| 谓词 | 主体 | 语义 | 本地/标准 |
|---|---|---|---|
| `SectionSpeedLimit(位置/区段, 值)` | 位置 | 该区段/位置的限速 | 本地扩展（标准轨道部分无此谓词） |
| `Limit(列车, 值)` | 列车 | 该列车的临时限速 | 本地扩展 |

顺带修掉编译器的**静默丢数据**：`_p_speed` 以前遇到「T1 速度 132 km/h，限速 120 km/h」
只产 `HasTrainSpeed`，「限速 120」被直接丢弃；现在追加 `Limit(tid, 120)` 与对应 claim。

## 3 为什么不叫 `HasSpeedLimit`（一次自我纠正）

第一版把区段级改名 `HasSpeedLimit`，理由是"标准里有这个词"。核对原文后撤回：

| 事实 | 证据 |
|---|---|
| `HasSpeedLimit(x,limit)` 在 **§5.4 道路交通管控**（L442），§5.4 起于 L425、§6 起于 L468 | E1：原文行号 |
| 轨道部分 §6（L469–595）通篇只有 `HasTrainSpeed`（L506）、`HasTrainAcceleration`（L508），**没有位置级限速谓词** | E1 |
| 抽取产物 `bench/standards/its0293_1_rail.jsonl` 里也确实没有 `HasSpeedLimit` | E2：`load_terms` |

把道路谓词借来给轨道区段命名，等于**跨域借名**——台账上会凭空多出一条 `same`，
数字好看但结论是假的。故轨道侧定名 `SectionSpeedLimit`，判定 `absent`。

**顺带更正 N23 台账的一处条款误标**：原 `Limit` 条写「6.3.3 / L442」，把道路条款当成了轨道条款。
L442 属 §5.4，正确表述是"轨道部分无对应谓词"。

## 4 语义后果（必须记下来，不能藏）

两类限速若放在同一个本体里，缺任一类事实就只能答 UNKNOWN（开放世界假设）：
`SpeedWarning` 既可经区段规则成立、也可经列车规则成立，缺一条路就无法反证。

实测：`test_slow_train_makes_rule_silent_but_refuted` 在两类并存的模型里从 **REFUTED 变 UNKNOWN**。

处理方式（不是绕过）：

1. 生产夹具 `gate_runner` 的 `SRC_SPEED`/`SRC_COMPLIANT` **只保留区段级规则**，保 B3/B4 的"可反证"语义不变。
2. `tests/test_chain.py` 拆两套本体：`SRC`（仅区段级，保原语义）+ `SRC_BOTH`（两类并存，专测"编译产物能否被规则消费"）。
3. 新增 `test_missing_train_limit_degrades_refuted_to_unknown` 把这个后果钉住——它是**已知限制**，不是意外。

正确的彻底解法是「限速来源封闭」（`LimitsClosed(位置)`：只有声明该位置的限速来源已封闭，
才允许反证），这需要先定封闭假设的断言方式，留作下一单元（已写入 `HANDOFF.md §9`）。

## 5 真实结果

| 项 | 改前 | 改后 |
|---|---|---|
| 全量测试 | 1405 passed | **1409 passed / 0 failed**（+4：三链测试 + 道路/轨道区分测试） |
| 冻结哈希 | `gold`/`input` 一致 | 一致（逐位） |
| G2 三配置 | 56.67 / 50.00 / 36.67 | 56.67 / 50.00 / 36.67（逐位不变） |
| 编译产物 | `HasTrainSpeed(T1,132)`, `Limit(T1,120)` | 同（`Limit` 含义收窄为列车级） |
| 谓词数 | 16 | 17（`SectionSpeedLimit` 与 `Limit` 并存） |
| 台账 same/rename/partial/absent | 4 / 0 / 2 / 10 | 4 / 0 / 1 / 12 |
| 原始漂移率 | 75.00%（12/16） | 76.47%（13/17） |

**这个回升不是进步**：N25 的 75.00% 是靠把一条 `partial`（限速，且出处还标错）算进"相关"得来的；
N26 拆开后两条都老实记 `absent`，分母也从 16 回到 17。数字上去、结论更诚实。

探针实测（两类规则分别跑，同一份编译产物的三个事实）：

```
[只有区段级规则] 事实=['HasTrainSpeed(T1, 132)', 'Limit(T1, 120)', 'Occupies(T1, Section_BC)']
[只有区段级规则] 新增=[]                    → 结论 UNKNOWN
[两类限速并存]   新增=['SpeedWarning(T1)']  → 结论 ENTAILED
```

## 6 已知限制

1. 编译器仍无法把"限速 120"挂到位置上——题面没给位置时只能挂列车。要真正修好，需要"限速归属投影"
   （列车在某区段时，把列车级限速投影到区段），属知识层工作，本轮不做。
2. 两类限速并存时的 REFUTED→UNKNOWN 退化未解决，只做了隔离与固化。
3. `SectionSpeedLimit` 的粒度是"区段"，标准所说的"位置"更细（可能是里程点）；本地无位置常量，
   无法验证更细粒度。
4. `SectionSpeedLimit` 未接入 `limits.py` 的阈值来源链（`CAPACITY_PRED`/`GAP_PRED` 同级），
   目前只作规则事实使用。
