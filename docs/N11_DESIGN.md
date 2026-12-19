# N11 设计：外部真实数据接入（先立 `Claim` 中介，再谈入库）

> 前置：N10 统一了四源产出；N10b 补了 A4 消融。本文处理"数据从哪来"这个最大的单点风险。
> 数据源：`T/ITS 0293.1-2025 自主式交通系统 交通语义表示语言 第1部分：通用定义`（团队资料，本地已抽取文本）。

## 1 为什么不能直接入库

外部文本一进 `FactStore` 就获得了与本地事实同等的地位。两个后果：

1. **矛盾被静默覆盖**：标准说 `LetDispatchingCommand(train, command)`，本地实现可能叫 `Dispatch`，
   两者并存只会让推理多出一条路径，不会报错。
2. **自造词被当成标准词**：本地夹具里 13 个谓词是自造的，一旦混进"基于国标"的叙述，
   后续任何关于"合规"的结论都不成立。

所以顺序必须是：**原文 → `Claim`（带出处）→ 与本地词表对照 → 人工裁决 → 才允许入库**。

## 2 抽取：不手写、可回溯

`bench/ingest_standard.py` 直接从标准正文逐行抽取，产出 `bench/standards/its0293_1_rail.jsonl`。

| 设计点 | 做法 | 原因 |
|---|---|---|
| 章节定位 | 按标题文字（「轨道交通语义表示术语定义」→「水运交通语义表示术语定义」；「轨道交通场景术语表示」→「附录C」） | 不硬编码行号，标准改版后仍可用 |
| 跨行定义 | 先拼"逻辑行"：遇到新定义起点或条目编号 `a)` 即停 | 标准里 `HasControlZone(center,` / `zone) ，…` 是断开的 |
| 页码噪声 | 拼接到 `===== PAGE n =====`、`T/ ITS 0293…`、纯数字行时跳过 | 否则会污染 `desc` |
| 全角括号 | `[（(]` / `[）)]` | `IsMaglevTrain（x）` 用的是全角 |
| 无标点定义 | 分隔符可选：`Name(args)表示…` | §6.1 e) `IsOperationControlCentre(x)表示…` 没有逗号 |

结果：**53 条，去重 51 个谓词**，每条带 `source` + `line` + 原文 `text`。
回溯校验 `citation_ok()` 逐条检查 `文件:行号` 附近是否真出现该谓词名：**53/53 通过**。

## 3 本地词表：三处自动汇总，不手写

`bench/ingest_runner.local_vocabulary()` 取三处并集：

1. 夹具本体 `SRC_KNOWN/SPEED/COMPLIANT/PERMIT` 的签名（排除 `builtin`）；
2. 30 族夹具实际生成的原子（含查询目标）；
3. 90 条样本经编译层产出的原子（文本需重新 `parse` 成原子）。

得到 16 个本地谓词。**手写清单只能自证，自动汇总才能证伪**。

## 4 结果：本体漂移率 81.25%

| 类别 | 条数 | 明细 |
|---|---|---|
| 已对齐（同名同元数） | 3 | `HasTrainSpeed`、`IsTrack`、`IsTrain` |
| 同名不同元数 | 0 | 无 |
| 本地自造 | 13 | `Compliant、IsSection、Limit、MustStop、Occupies、Permit、Rain、SectionClosed、SectionState、Speed、SpeedWarning、State、WorkZone` |
| 标准有、本地未实现 | 48 | 见报告 §3 |

**这个数字的用途不是自责，而是划界**：论文里不能写"基于国标的谓词体系"，只能写"在自建小型本体上验证机制，谓词命名部分沿用国标"。

补充事实：标准自身有 **5 个谓词只在附录 B.2 出现、正文 §6 未定义**（`HasPathConflict`、`HasTravelPriority`、`IsControlCenter`、`IsTrackSegment`、`LetDispatchingCommandIssued`）。任何声称"完全实现国标"的系统都得自行补定义。

## 5 冲突候选：机器检出 3 条，人工补 2 条

| 类型 | 谓词 | 行号 | 需裁决什么 |
|---|---|---|---|
| duplicate | `IsTrain` | 500 / 764 | §6.2 与附录 B.2 各定义一次，是否同一概念 |
| duplicate | `IsSwitch` | 558 / 766 | 同上 |
| prefix | `LetDispatchingCommand`(2) / `LetDispatchingCommandIssued`(4) | 580 / 778 | 前者主体是**调度员**、无时刻；后者主体是**控制中心**、带时刻 t |

机器规则只覆盖「同名 / 拼写 / 前缀」，另两处靠人工阅读：

1. `IsTrack`（§6.3 i）vs `IsTrackSegment`（附录 B.2 b）：粒度不同，直接决定容量约束的计数对象。
2. 控制中心三名并存：`IsOperationControlCentre`（§6.1 e）、`IsRailTrafficControlCenter`（§6.4 a）、`IsControlCenter`（附录 B.2 d）。

**第 3 条尤其重要**：它同时牵动 K3（主体）与 K4（时间）——"谁下的令、何时下的"正是我们声称能处理的两个维度，
而标准自己在这一点上不一致。这不是我们的缺陷，是真实世界的语义债务。

## 6 顺带查出的本地缺陷（本轮只登记，不改）

`Occupies` 在夹具本体里是**二元** `Occupies(Train, Track)`，编译层实际产出**三元** `Occupies(T1, Section_BC, 10)`。
凡是"编译产物 → 规则链"的路径，二元规则头匹配不上三元事实，规则会**静默不触发**。
B1 只查 `claims` 不跑推理，所以此前没暴露。修它要同步动夹具、规则与 N8 区间语义，超出本单元。

测试 `test_local_has_an_internal_arity_inconsistency` 把这个缺陷钉住，避免被"悄悄改好一半"。

## 7 与 `Claim` 的衔接

53 条条款 → `Claim(origin="ingest", kind="signature", status="ENTAILED", evidence=("文件:行号",))`。
`profile` 显示全部 `determined`——因为来源权威、状态已定，不需要推断。

裁决为"矛盾"的候选会以 `CONFLICT` 进入 N10 的 `conflict` 类，与 B2/B4 的 6 条冲突同一套统计。
**这是 N10 与 N11 的接口**：一个管"分类"，一个管"来源"。

## 8 已知限制

1. 只抽"谓词定义"，未抽"规则条款"——标准里的容量/间隔约束还没进来。
2. 参数只有名字，无类型、无单位；`HasTrainCapacity` 的单位标准未写明。
3. 只覆盖轨道交通（§6 + 附录 B），道路（§5）与水运（§7）未抽。
4. 同名匹配会低估概念对齐：`Speed` 与 `HasTrainSpeed` 概念对应但名字不同，未计入"已对齐"。
5. 冲突候选的三类规则无法覆盖语义级不一致，仍需人工通读。

## 9 下一步

1. 修 `Occupies` 签名分裂（D-20），并把 N8 区间语义统一到三元。
2. 抽"规则条款"：从标准/规程里取带条件的约束，作为 `RuleStore` 的外部来源。
3. 用国标谓词重写 B3/B4 夹具（`HasTrainSpeed`/`IsSwitch`/`HasPathConflict`），
   使"漂移率"从 81.25% 降下来——**这是可量化的改进指标**，也是 G1 之外的第二个工程闸门。
