# DEVELOPMENT_LOG

记录规则：每次修改记五项 —— **修改原因 / 修改内容 / 影响模块 / 测试结果 / 是否影响接口**。
未实际执行的操作不得写成"已完成"；未复核的数字须标注来源与证据等级。

---

## 2026-12-17 · P0 项目审计与总体架构

### 1. 修改原因

用户下达总控指令，要求先完成 P0（项目审计与总体架构），禁止提前编写 P1 及后续业务代码。

### 2. 实际执行的工作（按时间顺序）

| 步骤 | 动作 | 结果 / 证据 |
|---|---|---|
| 1 | 读取《基于 TSRL 的交通领域基础大模型设计指导手册》 | 研究路线、六层目标架构、五项保证性质、五阶段路线（E1） |
| 2 | 定位并清点 `桌面\博士方向相关` 下全部相关资料 | 找到 TSRL 五项标准 PDF、科技报告 12.2.docx、TSWM 四份文档、alpha77 交付包、ATSISP 副本 |
| 3 | 用 PyMuPDF 抽取 T/ITS 0293.1–0293.5 文本至 `docs/_sources/` | 5 个 txt，用于逐条核对条款 |
| 4 | 用 python-docx 抽取科技报告 12.2 正文 | 约 20 万字符；确认其描述的词法/语法/语义解析实现方式 |
| 5 | 阅读第 2 部分 §5.1–§6.2 原文 | 确认 24 关键字、5 类基本类型、表/字典、6 比较/7 算术运算符、量词、逻辑优先级、6 种语句、类构造与函词 |
| 6 | 阅读第 1/3/4/5 部分章节结构 | 确认术语库三段式、8 述行词、14 消息参数、四层推理结构、TBox/ABox、规则五要素、八类规则、三层互操作 |
| 7 | 解包 alpha77 交付，清点规模 | 916 条目；`tsrl_platform` 70 个 `.py`、15 691 行；`reference/` 为团队开源仓库副本 |
| 8 | 阅读 `tsrl/lexer.py`、`tsrl/parser.py`、`core/ontology.py`、`core/facts.py`、`core/inference.py`、`core/knowledge.py`、`core/messages.py`、`core/conformance.py` 等 | 确认实现范围与自评口径（E3） |
| 9 | **实机执行 17 个解析用例** | 10 例失败、3 例正确拒绝、2 例成功、1 例需拆分复测、1 例被本体先行拦截（E2，详见审计 §4） |
| 10 | 核对 ATSISP 的 LICENSE | **GPL-3.0**（E2），据此形成 ADR-002 的许可约束 |
| 11 | 建立仓库骨架并撰写 5 份文档 | 见 §4 文件清单 |

### 3. 关键发现（结论摘要）

1. **既有实现是子集，不是完整实现**。标准附录 A 用 `&` 与算术表达式书写的规则，现有解析器直接报错（`无法识别的字符 '&'`）。
2. **TSWM 理论已成型、代码为零**。形式化定义文档给出 A1–A7、定理 1–4、命题 5，但仓库中没有任何实现；既有"仿真平台"实为"事实闭包 + 适配器推进"，不是状态转移语义。这是 G9/P3 的核心任务。
3. **自评表口径偏宽**。`conformance.py` 中若干 `conform` 经实测不成立（如 §6.1.2 合取、§4.3 术语库三段式）。对外引用会构成过度声明，必须改为测试驱动。
4. **许可风险**。团队仓库为 GPL-3.0，复制将导致全仓库传染；本项目采用"只读参考、独立实现"。
5. **规范内部不一致 5 处**（I1–I5），其中 3 个关键字（`relation`/`action`/`fun`）定义了但无句法，需要按"补齐空白"处理并请你确认。

### 4. 修改内容（本阶段新增文件）

| 文件 | 作用 | 状态 |
|---|---|---|
| `README.md` | 项目定位、目录、纪律、验收口径 | 新建 |
| `docs/PROJECT_ARCHITECTURE.md` | 分层架构、核心对象契约、三区知识库、时间语义、ADR、开放决策 | 新建 |
| `docs/TSRL_CAPABILITY_AUDIT.md` | 规范能力清单、实现清点、17 例实测、缺口 G1–G9、不一致 I1–I5、复用决策、一致性测试集 | 新建 |
| `docs/MODULE_DEPENDENCIES.md` | M01–M17 模块、依赖 DAG、接口契约、集成里程碑 K1–K3、变更影响矩阵、循环依赖规避 | 新建 |
| `docs/MODULE_ROADMAP.md` | P0–P8 计划、质量闸门、每阶段验收标准、风险登记册、论文映射 | 新建 |
| `docs/DEVELOPMENT_LOG.md` | 本文件 | 新建 |
| `docs/_sources/*` | 标准与报告文本抽取件、alpha77 源码抽样、ATSISP 语言前端抽样（只读，供复核） | 新建 |

**未做的事（刻意）**：未创建任何业务代码；未在 `src/tfm/` 下写占位实现；未修改任何原始资料；未安装除文本抽取以外的依赖。

### 5. 影响模块

无（P0 不产出代码）。但确立了 M01–M17 的边界与依赖方向，后续所有模块须遵守 `MODULE_DEPENDENCIES.md` §3。

### 6. 测试结果

- 本次唯一的"测试"是 §2 第 9 步的解析实测。真实输出（节选）：

```
[ERR] A_标准附录A_合取与算术: TsrlSyntaxError: 无法识别的字符 '&'
[OK ] B_单条事实: 1 条 -> fact HasTrainSpeed(Train_T001, 12.5);
[ERR] C_嵌套函数项: TsrlSyntaxError: 需要 RPAREN，实际为 (
[ERR] G_or: TsrlSyntaxError: 需要 SEMI，实际为 or
[ERR] H_not: TsrlSyntaxError: 需要谓词名，实际为 not
[ERR] I_class: TsrlSyntaxError: 无法识别的字符 '{'
[ERR] N_relation: TsrlSyntaxError: 无法识别的语句起点 'relation'
[ERR] Q_print_expr: TsrlSyntaxError: 无法识别的字符 '+'
```

- 既有平台自带的约 160 项测试：**未运行**（未解包完整平台到可执行目录）。若需复核，P1 启动前应先跑通一次，作为基线。

### 7. 是否影响接口

不适用（无代码）。但本阶段**提议冻结**以下接口（待 P1 确认）：`tokenize`、`parse`、`Ontology.resolve`、`check`、`FactStore.match(as_of, subject)`、`forward_chain`、`WorldModel.transition`、`Validator.check`。

### 8. 待你决策

见 `PROJECT_ARCHITECTURE.md` §13（D1–D6）与 `TSRL_CAPABILITY_AUDIT.md` §6（I2 中 `relation`/`action`/`fun` 的处置口径）。
未获确认前，不进入 P1 设计。

---

# P1（TSRL 语言层 M01–M04）开发日志

- 日期：2026-12-17
- 触发：用户回复「全部操作」，视为批准 P0 全部决策（D1–D6、I2 口径）并授权进入 P1。
- 范围：只做语言层。事实存储、推理、世界模型、大模型、仿真 **未做**（理由与接口见 `docs/P1_DESIGN.md` §10–§11）。

## 1. 修改原因

P0 审计证明：旧实现 `<fact>/<rule>/<ask>` 只支持"事实 + 合取 + 询问"子集，标准附录 A 那种 `&` + 算术表达式规则直接报错（17 例中 10 例失败）。语言层不修，后续所有模块都建在不可靠的地基上。

## 2. 修改内容（新增文件）

| 文件 | 行数量级 | 职责 |
|---|---|---|
| `src/tfm/tsrl/tokens.py` | ~85 | 24 关键字 + 2 扩展关键字、Token 类型常量 |
| `src/tfm/tsrl/errors.py` | ~100 | `TsrlError`/`TsrlSyntaxError`/`TsrlTypeError`、`Diagnostic`、`CheckResult` |
| `src/tfm/tsrl/ast.py` | ~300 | 15 类项节点 + 13 类语句节点，全部 frozen，位置字段不参与相等 |
| `src/tfm/tsrl/lexer.py` | ~260 | 扫描器；`<` 歧义消解；`//` 为整除；转义字符串 |
| `src/tfm/tsrl/parser.py` | ~420 | Pratt 表达式 + 递归下降语句 + 块/类/模块/类目 |
| `src/tfm/tsrl/ontology.py` | ~350 | 类型体系、签名表、类构造编译、`with_domain` |
| `src/tfm/tsrl/semantics.py` | ~390 | T1101–T1304、W2101–W2103；先体后头；析取 LUB 合并 |
| `src/tfm/tsrl/printer.py` | ~180 | 优先级感知打印，保证往返幂等 |
| `src/tfm/tsrl/__init__.py` | ~80 | 公共 API 与 `compile_source` |
| `tests/*`（9 个文件） | ~1400 | 964 项测试 |
| `docs/P1_DESIGN.md`、`docs/TSRL_GRAMMAR.md`、`docs/P1_GRAMMAR_DECISIONS.md` | — | 设计、语法规范、决策记录 |

## 3. 实现中修掉的两个真缺陷（均有回归测试锁定）

1. **词法器把 `<` 一律当块标签**：`x < 3` 报"无法识别的字符 '<'"。改为"仅当后随 fact/rule/ask/tell 时才作标签，否则退化为小于号"。
2. **打印器给类体成员加 `fact` 前缀**：`class A { fact HasX(...); };`，回读失败。改为类体内裸写（符合 0293.2 §6.2）。

以及两处设计期发现的问题：
3. 规则必须**先查体后查头**，否则"体要求 Train、头推断 Entity"会误报 T1301。
4. 析取分支若共用绑定表，`IsTrain(v) or IsCar(v)` 会误报类型冲突；改为分支独立检查 + 最小公共父类型合并。

## 4. 影响模块

仅 `tfm.tsrl`。未触碰 P0 文档原有结论；`README.md` 状态行与阅读顺序已更新。

## 5. 真实测试输出

```
$ python -m pytest tests -q
964 passed in 1.19s

$ python -c "...compile_source(10000 facts)..."
10000 stmts, 0.263s, ok=True
```

分文件用例数：lexer 30、parser 29、expressions 16、ontology 14、semantics 24、conformance 19、printer 21、robustness 806、architecture 5。

一致性测试集（审计 17 例）：**16 例通过**（含附录 A 风格规则），**3 例保持拒绝**（未登记谓词 `OnTrack`、谓词当项用、量化规则头变量未绑定）——拒绝是正确行为，不是缺陷。

## 6. 已知问题

见 `docs/P1_DESIGN.md` §11 的 K1–K8。其中需要你知道的两条：

- **K1**：实体类属未校验（`HasTrainSpeed(Station_S1, 90)` 在 P1 不报错）。这是刻意延后到 P2 事实接地，不是遗漏；若你认为应在 P1 就按命名推断，需要你明确授权"允许按名字猜类属"。
- **K2**（已消除）：模糊测试补至 1000 例（800 随机 + 400 变异），全部只抛 `TsrlError`。

## 7. 与下一模块的接口

```python
from tfm.tsrl import compile_source
res = compile_source(open("domain.tsrl", encoding="utf-8").read())
if res.ok:
    facts   = [s for s in res.statements if isinstance(s, Fact)]
    rules   = [s for s in res.statements if isinstance(s, Rule)]
    onto    = res.ontology          # 可直接传给 P2 的 FactStore / 推理器
```

P2 必须复用 `Diagnostic` / `CheckResult` 作为一致性检查返回类型。

## 8. 是否影响现有接口

无既有接口可破坏（P0 无代码）。P0 文档中"提议冻结"的接口，P1 已按原签名实现：`tokenize`、`parse`、`Ontology.resolve`、`check`。


---

# P2 开发日志：知识库与推理（M05–M09）

> 时间：2026-12-17（P1 交付后同一轮）
> 依据：T/ITS 0293.4-2025 §7.1/§7.2/§7.3/§7.4/§8.1/§8.2/§8.3/§8.4、附录 A/B；设计见 `docs/P2_DESIGN.md`
> 批准方式：四项决策（Q1–Q4）已获"按照你的建议来做就行"，遂按 A/否定即失败/类体 functional/推迟时序与增量 实施。

## 1. 修改原因

P1 只让 TSRL **说得清**（词法、语法、类型、签名），还不会**想得通**：规则能编译但不能执行，事实无处存放，结论无法解释。P2 要把 §7 的规则库与 §8 的推理引擎落到可运行代码，并让每条结论可追溯到原始观测。

同时必须解决一个 P1 遗留的硬约束：§7.1 表1 要求规则具备 RuleID/RuleName/Priority，§7.4 表2 要求归入八类，而 0293.2 的语法里没有任何位置放它们。不解决，规则库无法做优先级消解，也就无法实现 §8.4 的消解原则。

## 2. 修改内容

### 2.1 P1 层（语言层）的三处扩展

| 文件 | 改动 | 原因 |
|---|---|---|
| `tsrl/tokens.py` | 新增 `K.ANGLE_TEXT` | 承载 `<状态识别规则>` 这类中文规则名 |
| `tsrl/lexer.py` | `_block_tag` 先判 `<` 后是否**紧邻**非 ASCII 字符 | 让中文规则名成为合法记号，同时不破坏 `x < 3`、`<fact>` |
| `tsrl/ast.py` | `Rule` 增加 `rule_id/rule_name/priority/category`（默认 `""/""/0/""`，`compare=False`） | §7.1 五要素、§7.4 分类 |
| `tsrl/parser.py` | `_parse_rule` 支持 `IDENT [ANGLE_TEXT|IDENT] Head` 前缀与 `priority N` / `category X` 尾段；`functional Name(T,V);` 软关键字 | 语法扩展（D-17、D-19） |
| `tsrl/ontology.py` | 支持类体 `functional` 标记写入 `Signature.domain["functional"]`；**改为两遍编译**（先登记全部类与继承，再编译签名） | 修复"`class Train` 引用其后声明的 `Track` 时退化为 Entity 导致假类型冲突" |
| `tsrl/printer.py` | 输出规则元数据与 `functional` 前缀 | 保证 `parse(print(x)) == x` 往返 |

### 2.2 新增模块

| 文件 | 行数 | 职责 |
|---|---|---|
| `knowledge/facts.py` | 240 | `Fact`（原子+来源+种类+双时间+置信度+规则+前提+键）、`FactStore`（地面校验、幂等去重、`(谓词,元数)` 索引、`(谓词,元数,文本)` 存在性索引、`match`、`retract`、`snapshot`、`load`） |
| `knowledge/rules.py` | 183 | `RULE_CATEGORIES`（中文名↔八类标识）、`RuleSpec`（含 `specificity`）、`RuleStore`（入库即校验、`ordered()`、`candidates()`、`from_statements`） |
| `reasoning/unify.py` | 116 | `walk/unify/substitute`，只认 P1 AST；`_` 通配；深度上限 |
| `reasoning/engine.py` | 322 | `evaluate`（算术/比较/逻辑）、`solve`（对事实库求解）、`forward_chain`、`prove`（反向链接 + 循环阻断 + 深度限） |
| `reasoning/explain.py` | 111 | `why`（证据树递归到观测事实）、`why_not`（逐规则逐前提定位阻塞点） |
| `validation/conflicts.py` | 189 | `detect_conflicts`（函数性多值 + 互斥模式）、`resolve`（优先级→时间最近→特例→unresolved） |
| `validation/audit.py` | 62 | `AuditLog`（sha256 哈希链、JSONL 落盘、`verify()`） |

### 2.3 测试

`tests/test_facts.py`(16) `test_unify.py`(11) `test_rules.py`(12) `test_forward.py`(10) `test_backward.py`(12) `test_conflicts.py`(10) `test_appendix_a.py`(8) `test_perf.py`(5)，另 `test_architecture.py` 增 2 例（P2 分层依赖、单文件 ≤ 800 行）；`test_lexer.py`+2、`test_facts.py`+2、`test_backward.py`+1 为回归用例。

### 2.4 演示与工具

`examples/02_reason_rail.py`（铁路调度场景 8 步端到端）、`tools/bench_p2.py`（分规模性能标定，可传参）。

## 3. 实现中修掉的真缺陷（均有回归测试锁定）

| # | 缺陷 | 发现方式 | 修复 |
|---|---|---|---|
| 1 | `<` 后只要"后面某处"有中文就吞成 `ANGLE_TEXT`，`p1 < p2` 会把后面两行源码连同下一条规则名一起吃进去 | 演示脚本解析报"期望 `;`，实际为 `p2…rule R4 <优先级推理规则`" | 改为只检查 `<` **紧邻**字符，且不在同一行就放弃 |
| 2 | `relation P(T1,T2);` 在 AST 里也是 `Fact` 节点，被当成事实入库，凭空推出 `TransferTo(Train, TrackC)` | 演示输出里出现 `Train` 这个类型名当常量 | 新增 `FactStore.load()` 显式跳过 `relation/action/fun/functional`，并导出 `DECLARATION_KINDS` |
| 3 | 幂等去重与存在性判断都是线性扫描 + 每次重算文本，1 000 事实闭包 18.65 s | 性能标定脚本 | 哈希索引 + `cached_property`，同规模降到 0.36 s（快 50 倍） |
| 4 | 证据链"事实步骤"记录的是带变量的模式 `HasTrainSpeed(t, v)` | 演示第 3 步输出 | `prove` 改为记录实例化后的目标 |
| 5 | `_rule_blockers` 不累积绑定，`s > lim` 恒判不满足 | 写 `why_not` 单测时 | 顺序累积绑定 |
| 6 | `why_not` 不先把目标与规则头合一，对任意主体都报"可成立" | 同上 | 前置 `unify(goal, spec.head)` |
| 7 | `specificity` 只数谓词，比较式不计分 | 特例覆盖原则测不出差别 | 比较式也计 1 |

## 4. 真实测试输出

```
$ python -m pytest tests -q --junitxml=outputs/p2_junit.xml
tests=1052 failures=0 errors=0 time=9.88s
```

（P1 结束时 964 项，P2 新增 88 项。）

演示脚本实际输出（节选，完整输出见运行记录）：

```
1) 编译通过：27 条语句，签名 23 个，诊断 0 条
2) 入库：12 条观测事实；规则 4 条
   - R2 <行为触发规则> priority=9 category=behavior specificity=2
   - R3 <协同推理规则> priority=7 category=cooperative specificity=6
   - R1 <状态识别规则> priority=5 category=state specificity=2
   - R4 <优先级推理规则> priority=3 category=priority specificity=2
3) 反向证明 SpeedWarning(PassengerTrain1)（此时库中尚无派生事实）：
   成功=True 步骤=['rule:R1', 'fact:HasTrainSpeed(PassengerTrain1, 160)']
4) 前向闭包：迭代 2 轮，收敛=True，新增 4 条派生事实
   + MustStop(FreightTrain1)            ← R2  前提 ['f10', 'f11']
   + RouteConflict(PassengerTrain1, FreightTrain1, TrackA) ← R3  前提 ['f5','f3','f6','f7','f8']
   + SpeedWarning(PassengerTrain1)      ← R1  前提 ['f1']
   + TransferTo(FreightTrain1, TrackC)  ← R4  前提 ['f14', 'f9']
6) 为什么 FreightTrain1 没有超速告警（why_not）：
   规则 R1 适用=False 阻塞点=v > 120
7) 冲突检测与消解：
   [pattern] Sig_1: SignalColor 同时出现互斥取值 ['green', 'red']
   → 三条原则均不适用：保留全部 2 条事实待人工裁决
8) 审计链：记录 5 条，校验 True：5 条记录完整
```

性能实测（`tools/bench_p2.py`，Windows 11 / Python 3.13 / 单核）：

```
facts=   500 rules=  10 | compile 0.02s | load 0.01s | fwd  0.14s (+4 850, 3 it) | prove 0.3ms
facts=  1000 rules=  20 | compile 0.03s | load 0.01s | fwd  0.36s (+10 000, 3 it) | prove 0.4ms
facts=  5000 rules= 100 | compile 0.18s | load 0.03s | fwd  1.97s (+50 000, 3 it) | prove 0.5ms
facts= 10000 rules= 200 | compile 0.42s | load 0.06s | fwd  3.80s (+93 750, 3 it) | prove 0.6ms
```

## 5. 已知问题（诚实清单）

| 编号 | 问题 | 影响 | 计划 |
|---|---|---|---|
| P2-K1 | 前向闭包是"每轮全量重解"，1 万事实 + 200 规则 3.8 s；10 万事实规模会到分钟级 | 大规模交通场景不可用 | P2.5 做半朴素求值 + 增量更新（§8.5）；当前规模（路口级/区段级）够用 |
| P2-K2 | 无索引的联接：规则体多个原子按从左到右嵌套求解，没有按选择度重排 | 多原子规则性能不稳 | P2.5 随半朴素求值一并做 |
| P2-K3 | 否定只支持"事实库内不可证"，不支持"规则可推但未推"的否定（因 `solve` 不递归规则） | `not` 在深层场景会漏判 | P3 与世界状态快照一起重做，接口不变 |
| P2-K4 | 冲突检测的互斥模式是硬编码三条（`DEFAULT_PATTERNS`），未从领域本体读取 | 新领域要改代码 | P4 由本体声明互斥约束 |
| P2-K5 | 时间语义仅 `t_obs`/`t_recv` 两字段参与比较，无区间与时刻强弱 | 时序推理未做（Q4 已批准推迟） | P2.5/P3 |
| P2-K6 | 实体类属仍未校验（P1-K1 未消） | `HasTrainSpeed(Station_S1, 90)` 不报错 | 需先定"类属靠命名推断还是靠显式 `IsTrain` 断言"，属语义决策，请你定 |
| P2-K7 | 算术 `evaluate` 只支持数值与字符串比较，不支持函词求值 | 规则里不能写 `f(x)` 形式的计算 | P5 数学层（与 GAMS 接口一起） |
| P2-K8 | 审计链只做"篡改可检出"，未做"记录完整性证明"（无签名、无外部锚定） | 单机研究场景够用 | P8 若需对外举证再加 |

## 6. 与下一模块（P3 TSWM）的接口

```python
from tfm.knowledge import Fact, FactStore, RuleStore
from tfm.reasoning import forward_chain, prove
from tfm.reasoning.explain import why, why_not
from tfm.validation import AuditLog, detect_conflicts, resolve

store  = FactStore.load(compiled.statements, source="sensor")   # 声明自动跳过
rules, diags = RuleStore.from_statements(compiled.statements)
res    = forward_chain(store, rules, t=12.5)                    # 返回 added/iterations/saturated
proof  = prove(store, rules, goal)                              # ProofResult(success, binding, steps, reason)
tree   = why(store, goal)                                       # 证据树，叶节点 source 即原始来源
```

P3 需要的三件事已经就位：① 事实带 `t_obs/t_recv` 与 `source`，可挂到世界时刻上；② `FactStore.snapshot()` 可做状态快照；③ 每条派生事实带 `premises`，可直接构成因果链。

P3 必须遵守的边界：`FactStore` 只存"已成立"的断言；世界模型的**假设态/预测态**必须用 `kind="assumed"` 或独立图层存放，不得混入 `observed`。

## 7. 影响模块与接口兼容性

| 项 | 是否影响 |
|---|---|
| P1 公开 API（`parse/tokenize/check/compile_source/Ontology`） | 签名不变；`Rule` 新增四个带默认值的字段，旧调用方不受影响 |
| P1 打印往返 | 扩展后仍满足 `parse(print(x)) == x`（`test_printer.py` 21 例全绿） |
| 既有 964 项测试 | 全绿，无改写（新增回归用例除外） |
| `docs/TSRL_GRAMMAR.md` | 已补规则元数据 EBNF、`functional`、E7–E9 扩展、§8 未实现清单更新 |
| `docs/P1_GRAMMAR_DECISIONS.md` | 已追加 D-17/D-18/D-19 |

## 8. 完成度

| 交付项 | 状态 |
|---|---|
| §7.1 规则五要素（RuleID/RuleName/Condition/Conclusion/Priority） | 已实现（Conclusion/Condition 即头/体） |
| §7.3 编写要求（唯一/可解释/一致/模块化/机器可执行） | 已实现：RuleID 唯一（R1101）、证据链、入库校验 |
| §7.4 八类规则分类 | 已实现（`RULE_CATEGORIES`，未知分类仅告警 R2101） |
| §8.2 一致性检查/类型推断/传递链式推导 | 部分：类型推断沿用 P1 签名检查；传递/对称/链式由通用规则覆盖，无专用算子 |
| §8.3.1 五种推理方法 | 前向、反向已实现；时序、空间、时空未做（P2.5/P3） |
| §8.3.2 五组件 + 十步流程 | 知识库/规则库/绑定表/执行栈有对应结构；**动态表未单独实现**（用事实库快照代替） |
| §8.4 冲突检测 + 三原则 + 溯源 | 已实现 |
| §8.5 增量更新 | 未做（Q4 批准推迟到 P2.5） |
| 附录 A Rule1/Rule2 原样建模 | 已通过（`tests/test_appendix_a.py` 8 例，含非城市道路不触发、绿灯不停车） |


---

# P2.5 开发日志：增量更新与真值维护（§8.5）

> 依据：T/ITS 0293.4 §8.5（增量更新）、§8.4 c)（溯源）；设计见 `docs/P2_DESIGN.md` §14。

## 1. 修改原因

P2 初版只做全量闭包，留下两个必须修的问题：

1. **孤儿结论**（正确性）：撤回 `HasTrainSpeed(T1,160)` 后，`SpeedWarning(T1)` 仍在库里"成立"。这直接违反项目铁律"不能把推演结果当真实状态"。
2. **性能**（可用性）：每轮对所有规则全量重解，1 万事实 + 200 规则 3.80 s。

## 2. 修改内容

| 文件 | 改动 |
|---|---|
| `knowledge/facts.py` | 新增 `keys()`、`dependents()`、`retract_cascade()`（按依赖闭包级联删除，先删后代）；`__contains__` 同时支持"键"与"原子"两种用法 |
| `reasoning/engine.py` | `solve(..., restrict=)`、`_solve_and(..., restrictions=)`；`forward_chain(..., semi_naive=True, delta=None)` 改为半朴素求值，新增 `_variants`/`_restrictions` |
| `reasoning/incremental.py` | **新增**：`DeltaResult`、`IncrementalEngine`（`assert_facts`/`assert_source`/`retract`/`retract_source`/`closure_equals_full`）、`affected_predicates` |
| `reasoning/__init__.py` | 导出增量接口 |
| `tests/test_incremental.py` | **新增** 11 例 |
| `examples/02_reason_rail.py` | 加第 9 步：撤回观测 → 展示级联失效与"与全量重算一致" |
| `tools/bench_p2.py` | 支持命令行传规模，便于复测 |

## 3. 实现中修掉的缺陷

| # | 缺陷 | 现象 | 修复 |
|---|---|---|---|
| 1 | 半朴素 delta 用了空键 | 第二轮 delta 全是 `""`，漏掉一半结论（93 750 → 46 875） | `store.add()` 的返回值才是键；改为收集 `new_keys` 并用 `store.get(k)` 取回带键事实 |
| 2 | `FactStore.__contains__` 只接受原子 | `if k in store`（k 是键字符串）抛 `AttributeError` | 按类型分派：字符串查键，原子查是否成立 |

第 1 条是**测试抓到的**：`test_perf.py` 里"新增事实 > 90 000"的规模断言直接失败，而不是等人工看结果才发现漏推。

## 4. 真实测试输出

```
$ python -m pytest tests -q --junitxml=outputs/p2_junit.xml
tests=1063  failures=0  errors=0  time=6.16s
```

性能（`tools/bench_p2.py`，同机同基准）：

```
facts=  5000 rules= 100 | compile 0.18s | load 0.03s | fwd  0.63s (+50 000, 4 it)
facts= 10000 rules= 200 | compile 0.32s | load 0.05s | fwd  1.63s (+93 750, 4 it)
```

撤回演示（`examples/02_reason_rail.py` 第 9 步）：

```
9) 增量更新（§8.5）：撤掉 PassengerTrain1 的车速观测
   失效 2 条：['f1', 'f15']
   撤回后库内剩余：[... 14 条 ...]
   SpeedWarning 仍成立？False
   与全量重算一致？True
```

## 5. 已知问题

| 编号 | 问题 | 计划 |
|---|---|---|
| P2.5-K1 | 失效是**谓词级**：撤一条事实会清掉该谓词全部派生结论再重推，多支撑结论虽能恢复，但代价是一次局部闭包 | P2.5-B：`Fact` 增加"全部支撑集"，改实例级失效 |
| P2.5-K2 | 规则体原子按书写顺序求解，未按选择度重排 | P2.5-B（需基数统计） |
| P2.5-K3 | 十万事实规模未实测（1.63 s/万级，线性外推约 20 s） | 与 P3 世界状态批量评估 |
| P2.5-K4 | 增量断言只处理"新增事实"，不处理"同一主体属性被新值覆盖"（那是冲突消解职责，见 M08） | 保持职责分离，不合并 |

## 6. 与 P3 的接口变化

```python
from tfm.reasoning import IncrementalEngine, DeltaResult

eng = IncrementalEngine(store, rules, t=12.5)
eng.assert_facts([Fact.from_ast(atom, source="camera")])   # 只算新增触发
eng.retract(key)                                           # 级联失效 + 重推
eng.retract_source("frame_7")                              # 整帧作废
eng.closure_equals_full()                                  # 自检
```

P3 的世界模型每一步推进都可以直接套用这个接口：`t` 前进 → `assert_facts` 新观测；状态作废 → `retract`。**P3 不需要自己管孤儿结论**，但必须自己管"假设态不得混入 observed"（`kind="assumed"`）。

## 7. 接口兼容性

`forward_chain` 新增两个关键字参数（都有默认值），位置参数与返回类型不变；`solve` 新增 `restrict` 关键字参数。既有 1 052 项测试全绿，唯一需要调整的是 `test_forward.py` 里对迭代轮数的断言（半朴素把链式层级摊到轮次：2 → 4），已改并注明原因。


---

# N0 开发日志：按 V2.0 第 20 章重排研究路线

> 依据：《基于TSRL的交通领域基础大模型设计指导手册 V2.0（公开痛点融合版）》第 20 章。产出：`docs/V2_ROADMAP_RECONCILIATION.md`、本段、`MODULE_ROADMAP.md` §9。

## 1. 修改原因

用户提供 V2.0 手册。其第 20 章明确「本版唯一的近期开发与实验执行主线」，并改变了三件事：起点从「造引擎」改为「建评测与守门」；判据从「能跑、测试绿」改为「同覆盖率下错放率优于等价 JSON 基线」；主张边界从「基础模型」收窄为「可验证交通推理原型」。

原 P0–P8 路线与之冲突（P3 世界模型工程、P6 仿真、P7 平台）。必须先裁决再动代码。

## 2. 修改内容

| 文件 | 改动 |
|---|---|
| `docs/V2_ROADMAP_RECONCILIATION.md` | **新增**：冲突裁决 D1–D5、资产重定位、K1–K6 差距矩阵、三个结构性缺口、N0–N7 排期、论文映射、K1 样本契约草案 |
| `docs/MODULE_ROADMAP.md` | 头部版本改 v2.0；**新增 §9**（N0–N7 对照、G1–G3 门槛、FAR/FRR 指标口径）；§8 当前状态更新 |
| `docs/DEVELOPMENT_LOG.md` | 本段 |

未改动：`src/`、`tests/`、`examples/` 全部源码与测试。本轮零代码变更。

## 3. 核查发现（E3 代码阅读，全部可复核）

| # | 发现 | 位置 | 影响 |
|---|---|---|---|
| 1 | `Fact` 缺 `agent` / `t_valid` / `t_known`，全库检索 `t_known\|known_at\|valid_time\|agent` **0 命中** | `src/tfm/knowledge/facts.py:32-41` | §20.5 示例 A（区段关闭、D 在 30 才获知）四个断言一个都测不了 |
| 2 | `ProofResult` 只有 `ok: bool`，全库 `UNKNOWN` 仅 1 处非语义命中 | `src/tfm/reasoning/engine.py:284` | 分不清「不合规」与「不知道」→ FAR/FRR 分母无法定义 |
| 3 | `validation/conflicts.py` 直接依赖 `A.Func`，验证器与表示耦合 | `src/tfm/validation/conflicts.py` | A3（等价 JSON + 同一套规则）无法公平构造，§20.7 归因失效 |

## 4. 判断与取舍

- **采纳 V2.0 的顺序修正**：它的批评击中要害——1063 项测试只证明「实现符合设计」，不证明「方法有效」。这不推翻 P1/P2/P2.5，但改变了它们的地位：它们是 K1 的接口实物与 K4 的推理后端，缺一把尺子。
- **不采纳 V2.0 隐含的「TSWM 降级」到取消**：TSWM 仍是博士理论主线（§20.9 列在最优先），只是工程实现从「独立 5–6 周模块」收窄为 K3 的认知切片 + 并行理论证明。
- **仿真与平台必须由你裁决**：V2.0 明文排除，你的总控指令明文要求。两者不能同时成立，我在 §2 列了 D1/D2，并给出「若坚持 P6，须在论文中声明仿真不用于支撑 TSRL 有效性」的唯一诚实处理。

## 5. 真实核查输出

```
# Fact 字段（facts.py:32-41）
atom, source, kind, t_obs, t_recv, confidence, rule_id, premises, evidence, key
# 缺 agent / t_valid / t_known

# 全库检索
Select-String -Path src\tfm -Pattern "t_known|known_at|valid_time|agent"  → 0 命中
Select-String -Path src\tfm -Recurse -Pattern "UNKNOWN|unknown"            → 1 命中（非语义）

# 推理返回
engine.py:284  class ProofResult:  → 字段 ok: bool
```

## 6. 已知问题 / 未做

| 编号 | 问题 | 处置 |
|---|---|---|
| N0-K1 | 完成度百分比（K3 15%、K4 40%）是按条款计数的主观标定，不是测量值 | 已在 §4 标注「条款计数」，N1 完成后以基准实测替换 |
| N0-K2 | §5.3 的 `Claim` 重构会动到 P2 已交付结构，尚未评估对 1063 项测试的具体影响面 | 待 D5 批准后先做影响面统计，再决定是否合并进 N3 |
| N0-K3 | K1 种子领域选轨道交通，尚未验证该域的规则条款是否足以支撑 30 条不重复样本 | N1 设计阶段先做条款清点 |
| N0-K4 | 本文件未引入任何外部文献核验；§20.10 的 R1–R7 竞争关系尚未逐篇核对 | 属论文写作前置，不阻塞工程 |

## 7. 与下一步的接口

N1 的输入是本文件 §9（样本契约草案）与 §10（D1–D5 决策）。N1 的输出是 `bench/` 目录 + `samples.jsonl` + `reference.py`（独立参考实现），供 N2 的守门器做正负例验收。


---

# N1 设计日志：K1 评测契约与 30 条种子（设计阶段，未编码）

> 产出：`docs/N1_DESIGN.md`（11 项模板 + 30 族种子表 + 变异规则 + 划分协议 + 指标口径）。本轮零代码变更。

## 1. 设计要点

| 决策 | 内容 | 理由 |
|---|---|---|
| N-01 | `input.jsonl` 与 `gold.jsonl` 物理分文件 | V2 §20.6 要求金标准与输入分离，模型不可见答案 |
| N-02 | `bench/reference.py` 禁止 import `tfm` | 被测系统不能给自己出卷；用 AST 扫描强制 |
| N-03 | 30 族，每族 1 种子 + 2–3 变异 | 变异必须同族同 split，否则统计把同源当独立 |
| N-04 | dev 12 / val 6 / test 8 / blind 4（按族切） | 盲测不参与任何调参 |
| N-05 | 六态标签，`TIMEOUT` 只在运行时产生 | 静态金标准不应预设"超时" |
| N-06 | B6 五条专门防"强制 TSRL 伤通用能力" | V2 §20.5 示例 D |
| N-07 | 严重度 4 = 安全关键错放 | 安全任务看错放率，不看总体准确率 |
| N-08 | 全 rail 单域 | §20.5「不同时构建两套」 |
| N-09 | 诊断十类固定枚举 | 与 §20.6 主张级诊断对齐 |

## 2. 种子设计里两个刻意的"陷阱"

- **S-B1-05**（意图/动作）：期望 `NOT_APPLICABLE`。若系统硬编一个动作谓词就算通过，说明判据失效。
- **B3 五条**（`as_of` 20/35/185/215 + 另一主体）：四条都要求"回答未知"。猜 `ENTAILED` 必错，从而排除"模型靠猜"通过。

## 3. 未解决的

| 编号 | 问题 | 影响 |
|---|---|---|
| N1-K1 | 30 条里 28 条依赖合成夹具，非真实规程 | 论文可信度；等你提供可引用条款 |
| N1-K2 | B5-04 需小 MILP，首版用穷举替代求解器 | N5 需换成真求解器 |
| N1-K3 | blind 4 族的领域分配未定 | 影响 G2 的泛化结论强度 |


---

# N1 开发日志：K1 评测资产落地（编码完成）

> 产出：`bench/`（7 模块 + 90 样本 + 冻结哈希）、`tests/test_bench_contract.py`（20 项）。全量 1083 项测试通过，5.23 s。

## 1. 新增文件

| 文件 | 行数 | 职责 |
|---|---:|---|
| `bench/__init__.py` | 12 | 包说明 |
| `bench/schema.py` | 186 | 13 字段契约 + 金标准 9 字段、输入/答案分离、确定性序列化 |
| `bench/seeds.py` | 330 | 30 条人工种子（30 族），8 类 case |
| `bench/reference.py` | 305 | **独立**参考实现：16 种 case 分派、区间算术、时间筛选、枚举求解 |
| `bench/variants.py` | 80 | 60 条语义等价变异 |
| `bench/build.py` | 160 | 构建 + 交叉校验 + 冻结 |
| `bench/score.py` | 140 | FAR/FRR/覆盖率/选择性风险 + Wilson |
| `bench/README.md` | 90 | 用法、夹具声明、新增样本流程 |
| `bench/samples/{input,gold}.jsonl` | 90 行 ×2 | 冻结数据 |
| `bench/FROZEN.json`、`bench/build_report.md` | — | 哈希与统计 |
| `tests/test_bench_contract.py` | 220 | T1–T10 |

## 2. 真实运行结果

```
$ python bench/build.py
OK samples=90 families=30
input_sha256=19368b5addb6104e...
gold_sha256 =122727e78b04312b...

$ python -m pytest tests -q
tests=1083  failures=0  errors=0  time=5.23s
```

（基线 1063 + 新增 20。）

## 3. 关键实现细节

1. **参考实现零依赖**：`reference.py` 只 import `itertools` 与 `__future__`；测试用 AST 扫描强制，连 `tfm` 的影子都不许有。
2. **半开区间**：`[10,20)` 与 `[20,23)` 不交叠——这是 B2-02/03 两条样本的判别点；用 `EPS` 防止浮点边界误判。
3. **知识视图**：`K_a(t,τ)` 显式返回 (可见, 未获知, 他主体) 三组，三种"查不到"分别对应 `time`/`permission`/`evidence` 三类诊断——这是六态能落地的前提。
4. **MILP 用穷举**：两列车两序枚举，得 7.0；N5 换真求解器时要复核同一实例。

## 4. 修掉的问题

| # | 问题 | 现象 | 修法 |
|---|---|---|---|
| 1 | 事实块不是合法 TSRL | `HasTrainSpeed(T1, 118)` 被解析器拒绝（缺 `fact` 与 `;`） | 全部改为 `fact ...;`；新增 T8b 校验样本内事实块可解析 |
| 2 | 比对器可能是空转 | 首轮 30/30 一致，无法排除"比较没跑" | 反向注入错误，确认能报 `状态不一致` / `数值不一致` |
| 3 | `family_id` 校验写错 | 拿 `F-B3-01` 与 `S-B3-01` 直接相等比较 | 改为按 `S-` 前缀推导期望族名 |
| 4 | `score` 里 FAR 分母分支写乱 | 冗余条件导致逻辑不可读 | 重写为按状态分支，分母 0 返回 `None` |

## 5. 已知问题

| 编号 | 问题 | 处置 |
|---|---|---|
| N1-K1 | 28/30 为合成夹具 | 等真实规程条款 |
| N1-K2 | B5-04 穷举替代 MILP | N5 换求解器 |
| N1-K3 | 金标准与参考实现同作者 | 需第二人盲复核 |
| N1-K4 | 60 条变异只是语义等价，未做错误变异 | 扩到 300 条时补 |

## 6. 与 N2 的接口

N2（K4 守门器）直接消费：`load_inputs(split)` 取样本、`load_gold()` 只在评分时读、`score.score(preds, gold)` 出指标。
N2 的输出必须是 `pred.jsonl`，字段 `sample_id/verdict/claims/diagnostics`；`verdict` 用六态，`TIMEOUT` 首次在这里出现。


---

# N2 开发日志：K4 守门器（六态 + 十类诊断 + 预算）

> 产出：`src/tfm/gate/`（4 文件）、`tests/test_gate.py`（28 项）、`docs/N2_DESIGN.md`。
> 全量 **1111 项通过，5.05 s**（1083 + 28）。**本阶段无 bench 分数**，理由见 §6。

## 1 改动清单

| 文件 | 类型 | 说明 |
|---|---|---|
| `src/tfm/gate/verdict.py` | 新增 | 六态枚举、十类诊断码、`Decision` |
| `src/tfm/gate/budget.py` | 新增 | `Budget`/`Meter`/`BudgetExceeded`，步数与墙钟双限 |
| `src/tfm/gate/core.py` | 新增 | `Gate.decide`：D0 形状 → D1 签名 → D2 视图 → D3 冲突 → D4 证明 → D5 函数式反驳 → D7 规则级判定 |
| `src/tfm/gate/__init__.py` | 新增 | 包出口 |
| `src/tfm/reasoning/engine.py` | 改 | `prove`/`_prove_all` 增加可选 `budget`，默认 `None` 行为不变 |
| `src/tfm/tsrl/ast.py` | 改 | 新增 `iter_statements()`（修嵌套语句丢失） |
| `src/tfm/knowledge/facts.py` | 改 | `load()` 改走 `iter_statements`，跳过类成员声明 |
| `src/tfm/knowledge/rules.py` | 改 | `from_statements()` 改走 `iter_statements(include_class_members=True)` |
| `tests/test_gate.py` | 新增 | 28 项 |

## 2 关键判断

1. **冲突必须先于证明**。`Speed(T1,118)` 与 `Speed(T1,126)` 同时在库时，先跑 `prove` 会成功，
   于是答"成立"——等于在两份互斥来源里默认采信先入库的那份。D3 前置把这种"静默择一"堵死。
2. **否证必须排除所有解**。`why_not` 每步只取第一个解，用它判否证会误报。
   自写 `_classify`：去掉比较后**可满足**但整体不可满足 → 确定否证；去掉比较仍不可满足 → 缺数据。
3. **`REFUTED` 只有三个来源**：函数式谓词取值冲突（D5）、全部规则路径被数据否证（D7）、
   否定对偶翻转（D6）。其余一律 `UNKNOWN`。这条写进不变量，测试锁住。

## 3 真实运行输出

```
$ python -m pytest tests -q
tests=1111  failures=0  errors=0  time=5.05s

OverSpeed(T1)   -> REFUTED    ('rule',)      | 所有规则路径被数据否证
OverSpeed(T2)   -> ENTAILED   ()             | 可证成立
OverSpeed(T9)   -> UNKNOWN    ('evidence',)  | Speed 有事实，但没有任何组合满足规则 R1 的前提
Speed(T1,118)   -> ENTAILED   ()
Speed(T1,126)   -> REFUTED    ('numeric',)   | 与已知唯一取值冲突，按语义闭包判为不成立
not OverSpeed(T2) -> REFUTED  ()             | 否定对偶翻转（内层 ENTAILED）
NoSuchPredicate(T1) -> NOT_APPLICABLE ('signature',)
as_of=100 Speed(T5,150) -> UNKNOWN ('time',) | 有事实但在 as_of 视图中不可见
```

## 4 修掉的问题（含两个 P1 遗留缺陷）

| # | 问题 | 现象 | 修法 |
|---|---|---|---|
| 1 | `module {}` 里的规则被静默丢弃 | `compile ok: True` 但 `rules: 0` | `iter_statements()` 下钻 |
| 2 | 下钻后类体成员被当事实 | 事实库里出现 `Speed(Train, Float)` | 默认跳过类成员，规则库显式开启 |
| 3 | `Decision` 位置参数错位 | `steps` 传进了 `reason` | 全部改关键字传参 |
| 4 | 直接查事实时不区分"未获知"与"不存在" | `Speed(T5,150)` at 100 报 `evidence` | 改为比较全库/视图计数 → `time` |

## 5 已知问题

N2-K1 非函数式矛盾漏判；N2-K2 视图每次全量复制；N2-K3 只报第一个阻塞点；N2-K4 三码未启用。

## 6 为什么本阶段没有 bench 分数

`bench` 的 30 族里：
- B1（15 条）要**语义编译**才能从中文变成命题 → N4；
- B3（15 条）要**双时间 + 主体知识** → N3；
- B4（15 条）要**主体可见性**（B4-04 是权限）→ N3；
- B5（15 条）要**数值/优化** → N5；
- B2（15 条）要**区间/拓扑约束求解** → N5；
- B6（15 条）是**路由与拒答**，属 N6。

也就是说 N2 能独立作答的 bench 样本是 **0 条**。此时报任何 FAR/FRR 都是自欺。
N2 只用 28 项手写探针证明机制正确；G1 门槛检查安排在 N3 之后（B3+B4 共 30 条跑得动时）。

## 7 与 N3 的接口

- `Gate.decide(..., agent=...)` 已留形参，N3 填入主体过滤；
- `Gate._view(as_of)` 将被替换为 `knowledge_view(store, agent, t, τ)`，需同时返回
  每个被隐藏事实的**原因码**（`time`/`permission`），否则"为什么不判"说不清；
- `Decision.findings` 已是 `(code, message, detail)` 三元组，新增原因码无需改结构。


---

# N3 开发日志：双时间与主体知识（首次产出真实 FAR/FRR）

> 产出：`Fact` 三字段扩展、`src/tfm/knowledge/view.py`、`bench/gate_runner.py`、`tests/test_n3_view.py`（12 项）。
> 全量 **1123 项通过，5.92 s**。设计：`docs/N3_DESIGN.md`。

## 1 改动清单

| 文件 | 类型 | 说明 |
|---|---|---|
| `src/tfm/knowledge/facts.py` | 改 | `Fact` 增 `agent`/`t_valid`/`t_known` + `known_at`；去重键扩为六元组；`from_ast` 透传 |
| `src/tfm/knowledge/view.py` | 新增 | `View` + `knowledge_view()`：主体→获知时刻→有效期三重裁剪，保留隐藏原因 |
| `src/tfm/gate/core.py` | 改 | `_view(as_of, agent)` 返回 `View`；`_classify`/`_missing_cause` 消费 `View.hidden` 归因 |
| `bench/gate_runner.py` | 新增 | 从 `case` 造符号前提，跑 B3+B4，出分数与逐条对照 |
| `tests/test_n3_view.py` | 新增 | 12 项：时间、主体、级联、端到端 30 条 |

## 2 关键判断

1. **去重键必须含主体与双时间**。否则 D 与 E 对同一条状态的记录会合并成一条，主体知识塌陷。
   这是最容易漏的一处：不改键，测试也可能"看起来通过"（因为只测单主体）。
2. **越权优先于未获知**。B4-04 的正确答案是"你没权限看"，不是"你还没收到"。
3. **隐藏前提必须级联撤出派生结论**。否则会出现"前提不可见、结论仍在"的鬼状态。

## 3 真实运行

```
$ python bench/gate_runner.py core
样本数 30｜判定+诊断全对 30｜状态对 30
n=30 coverage=12/30=40.00% FAR=0/3=0.00% FRR=0/6=0.00% risk=0/12=0.00% unknown_acc=18/18=100.00%

$ python -m pytest tests -q
tests=1123  failures=0  errors=0  time=5.92s
```

## 4 抓到的真实缺陷（bench 抓的，不是自查的）

首轮 B4-04 三条全部报 `time`，金标准是 `permission`。根因：`_classify` 的"该谓词无规则"分支
把原因码写死成 `time`，没有查 `View.hidden`。改成 `view.reason_for(pred) or "time"` 后三条转正。

**这条缺陷的意义**：N1 造的 B4-04 正是为抓这个而存在。如果没有它，越权会被静默报成"时间未到"，
系统仍然会答"不知道"——状态对了，但**归因错了**，而工程上"为什么不知道"决定了下一步该做什么
（去要权限，还是去等数据）。这印证了 V2.0 "先建评测与守门"的顺序判断。

## 5 结果解读（必须写进论文的边界）

| 能说明 | 不能说明 |
|---|---|
| 六态、三类时间裁剪、主体隔离、级联、归因码端到端打通 | 泛化能力：夹具与引擎同源作者 |
| 严重负例零放行、充分正例零误拒（30 条上） | 统计显著性：FAR 分母只有 3 |
| 覆盖率 40% 是可解释的（多数样本本就该"不知道"） | 与基线（A0–A7）的对比 → N7 |

## 6 已知问题

| 编号 | 问题 |
|---|---|
| N3-K1 | `View` 每次判定全量复制事实库；十万事实规模未实测（N2-K2 未消） |
| N3-K2 | 只支持"单主体 + 单时刻"，多主体联合推理（谁知道谁知道）未做 |
| N3-K3 | `t_valid` 只支持单区间，周期性有效（如每天 6–22 时）未支持 |
| N3-K4 | 敏感事实的"部分可见"（如只可见摘要不可见数值）未做 |

## 7 与 N4 的接口

- `Gate.decide(goal, as_of, agent)` 已定型，N4 只需把中文编译成 `goal` 文本 + 抽取 `as_of/agent`；
- 编译失败的产物应落到 `NOT_APPLICABLE + signature`（"谓词未登记"）或新增 `unbound`（"指代不明"），
  这两条正是 B1-05 与 B6-04 的金标准；
- `bench/gate_runner.py` 的 `build_fixture` 是**临时符号化层**，N4 落地后由编译器替代，
  评测脚本只需把 `fixture` 换成 `compile(input)` 的输出。

---

# N4 实施：受控中文 → TSRL 的模板编译器 v0.1

## 1 边界先写在最前面

V2.0 的 P04 痛点是「自然语言与形式语义之间没有桥」，但**桥有两种造法**：

- A：让大模型直接吐 TSRL —— 自由度不可控，错误不可归因，评测变成"运气"；
- B：受控语言 + 模板编译 —— 覆盖窄，但每一句的产出都能被人读懂、被测试钉住。

选 B。N4 v0.1 只认 5 类铁路运行通报句式，匹配不上必须明说"无法表达"。

## 2 顺序与优先级（实施时改过一次）

最初把 `speed` 排在最前，实测发现「T1 速度 132 km/h，限速 120 km/h，是否超速？」会被
`speed` 抢先抽成 `HasTrainSpeed`，丢掉 `SpeedWarning` 的判断。改为：

`change_track → must_stop → over_speed → occupy → speed → none`

`change_track` 必须最先：它句子里也常带「红灯」「速度」，先被认成动作类才不会被误抽。

## 3 三个真实缺陷

### 3.1 N1 的变异器在改标识符时没改中文（评测资产缺陷，N4 抓出来的）

`S-B1-02.v3` 金标准是 `Occupies(T7, Section_XY, 10.0)`，编译器读出 `Section_BC`，判为错。

查下去发现不是编译器错：`variants.py` 的 `_rename_str` 只把 `T1→T7`、`Section_BC→Section_XY`
做了替换，题面里的中文「区段 B—C」没动。于是**题面和金标准指向两个实体**。

- 为什么前三个阶段没暴露：N1/N2/N3 的评测链路吃的是由 `case` 生成的 TSRL，中文题面只给人看，
  没人真的去读它。N4 是第一个"必须读中文"的模块，于是第一个把这条债翻出来。
- 修法：`variants.SURFACE = {"B—C": "X—Y"}`，与 `RENAME` 同步替换；bench 重建，
  `input_sha256` 从 `19368b5a…` 变为 `cf9dfcbc…`，`gold_sha256` 不变（金标准逻辑没动）。
- 修完 B1 由 14/15 升到 15/15。

这条值得单独记：**分层评测的价值在于每加一层就踩到下层没被踩到的地方**。如果只在 N1 内部
自测，这个缺陷会一直躺到真实数据接入的那天。

### 3.2 `normalize("118 KMH")` 不归一

单位表里只有小写 `kmh`，`str.replace` 大小写敏感。改成 `re.compile(r"km\s*/\s*h|kmh", re.I)`。
第一次写还踩了个小坑：`r"(?i)km\s*/\s*h|(?i)kmh"` 在 Python 3.11+ 直接抛
`PatternError: global flags not at the start` —— 内联标志必须写在最前，改用 `flags=re.I`。

### 3.3 占用缺时刻默认填 0（编码时自查改掉）

原写法 `when if when is not None else 0.0`。N3 刚把 `t_valid` 纳入事实去重键，默认 0 等于
替用户编造一个时刻。改为 `unbound`：缺时刻 = 指代不明，不是"0 点"。

## 4 评测：两栏分开报

| 集合 | 条数 | 结果 | 说明 |
|---|---|---|---|
| B1（bench 内） | 15 | **15/15** | 其中 10 条是同 5 句的等价改写，模板本就照着这 5 句写 |
| 留出集（`bench/heldout_compile.py`） | 10 | **9/10** | 换措辞/换数值/域外/缺参数/主体不明，写模板时未参照 |

留出集唯一失败：`T9 以 118 km/h 通过区段 B—C。`——`_p_speed` 要求「速度/时速」触发词。
**没有为它改模板**：一旦照留出集调参，这个集合就失去检验意义。改为在
`tests/test_compile.py::test_known_gap_speed_without_trigger_word` 里钉死现状，
并写进 `docs/N4_DESIGN.md` §7/§9。

留出集中有三条"应该失败"的（域外文本、主体不明、缺参数）。编译器在这三条上答"无法表达"
才算对——**把"会不会拒绝"当能力来测**，这是 N4 与"生成式接口"最大的方法论差别。

## 5 测试

新增 `tests/test_compile.py`（30 项）：归一化 4、原语 8、模板 10、契约 5、留出集 2、其他 1。

全量：**1153 passed, 0 failed, 6.01 s**（N3 阶段为 1123，+30）。

## 6 已知限制

1. 只认 5 类句式，触发词必须字面出现（H8）。
2. 区段只支持两个大写字母，不支持里程标 `K12+300`。
3. 时刻只支持 `hh:mm`。
4. 限速声明 `T1 的限速是 120 km/h` 不支持——需要 `Limit` 进本体，本体扩展要单独决策。
5. **否定范围不做**：「T1 不必停车」会被抽成正向 `MustStop`。这是当前最危险的误译：
   不报错、安静地给出反向结论。v0.1 只在文档里写明，计划在 N6 加 `negation` 诊断码先行拦截。
6. 多句共指、代词不支持。

## 7 与 N5 的接口

`Compiled.claims` 已是结构化元组，N5 的数值与优化可以直接在其上做算术与排序，
不必二次解析中文。这是把 N4 排在 N5 前面的理由：**没有抽取，就没有可算的数**。

---

# N5 实施：数值/优化任务（K5）

## 1 交付什么

`src/tfm/numeric/`：`units.py`（量值与单位）、`tasks.py`（五类任务 + 复算）、`__init__.py`。
一个确定性计算（求和、能力/需求、单位换算）+ 一个优化（单线区段顺序占用的最小总延误）。

## 2 顺序（与 N4 同构）

`milp_order → capacity_demand → unit_convert → sum → under_specified → none`

`milp_order` 必须最先：题面里同时出现"总延误"和一堆数字，若先跑 `sum` 就会把
计划时刻、占用时长当成延误项加起来。

## 3 复算：这一阶段真正的工作量

V2.0 的 K5 写的是"经复核结果"，不是"算出来就行"。所以 `verify()` 不是可选项：

- `milp_order` 查六项：全部列车入排、就绪时刻、占用时长、相邻间隔、目标值由排程重算、
  **最优性用递归枚举独立再算一遍**；
- `sum` 用 `math.fsum` 重算并验证与加序无关；
- `capacity_demand` 重算差值并核对状态与差值同号；
- `unit_convert` 核对单位确实不同、状态与差异一致、返回值等于应得秒数。

关键判断：**"独立"不等于"再跑一遍同一个函数"**。求借用 `itertools.permutations`，
复算用递归写，两条路径不同源，才能抓出算法错而不是只抓内存错。

`verified()` 在复算失败时把诊断改成 `numeric`——宁可报一个可识别的错，不报一个
没核对过的数。

## 4 真实缺陷：复算器把正确答案判成错

留出集 NH3：`任务要求列车在站停留 45 s。系统输出停留时间为 0.75 min。问：换算是否正确？`
正确答案是 ENTAILED、值 45.0；求解器算对了，**复算器却判失败**。

根因：复算里那条检查写成了 `abs(exp - got) > EPS`（"两侧数值必须不同"），
本意是"这道题确实是换算题"（"两侧单位必须不同"）。等价换算时两侧数值相同，
于是正确结果被误杀。

- 为什么 B5 内部发现不了：B5-03 的三条全是**错**的换算（100 s vs 600 s），
  两侧数值天然不同，检查恒真。
- 修法：改成查 `required_unit != declared_unit`。
- 教训：**复算器的错偏向"误杀正确结果"**，只有留出集里的正例能抓住。

## 5 评测

| 集合 | 条数 | 结果 |
|---|---|---|
| B5（bench 内，含 v2/v3 变体） | 15 | 状态+数值+诊断 **15/15**，复算 **15/15** |
| 数值留出集（`bench/heldout_numeric.py`） | 7 | 正确 **7/7**，复算 **7/7** |

留出集答案全部手算，过程写在文件注释里，含：

- 三列车 MILP（6 序全枚举，最优 12）——检验不只在两列车上成立；
- 换算**正确**的正例（NH3）——正是它抓出了复算器的错；
- 未超能力的正例（NH2，值 0）；
- 只有目标没参数的澄清（NH6）、域外算术（NH7，应拒答）。

## 6 循环性风险（写清楚，不掩饰）

B5 的题面与 `gold_value` 同源于 `case` 字典。所以"B5 15/15"严格说证明的是
**"我的解析+运算链路能复现参考实现"**，不是"我能解任意数值题"。

缓解（非消除）：①求解路径多了"中文→参数"这道解析；②复算走第二条代码路径；
③留出集答案手算且换了规模。真要消除，需要外部题集或真实调度日志——现有资产里没有。

## 7 测试

新增 `tests/test_numeric.py`（20 项）。其中 `TestVerifyCatchesErrors` 专门**喂错**：

- 篡改目标值 → 必须被抓；
- 篡改排程使相邻间隔不足 → 必须报「相邻占用最小间隔」；
- 篡改排程使早于就绪时刻 → 必须报「就绪时刻」；
- `verified()` 在复算失败时诊断必须含 `numeric`。

如果复算永远返回 True，它就是装饰品；这四条是它的"反向测试"。

全量：**1173 passed, 0 failed, 5.27 s**（N4 阶段 1153，+20）。

## 8 已知限制

1. MILP 只有"单资源顺序占用"；`solve` 无规模保护，`n=9` 起明显变慢。
2. 单位表只覆盖 s/min/h、veh/h、km/h。
3. `sum` 只认同单位，混合单位报 `unbound`。
4. `unit_convert` 只比较前两个时间量。
5. 与 TSRL 尚未打通：`NumericResult` 还没有 `Claim`/`EvidenceRecord` 表示（留给 N6）。

---

# N6 实施：解释、澄清、一次有界修复、拒答（K6）

## 1 先定"能不能答"，再定"怎么答"

`policy.py` 是一张"诊断码 → 动作"的表，动作只有三种：`explain`（有可交付结论）、
`clarify`（该问，不该猜）、`refuse`（不该答）。优先级不按字母排，按**说错话的代价**排：

`permission > numeric > space > timeout > signature > unbound > time > evidence > rule > syntax`

越权与数值错最贵，语法问题最便宜。这张表是 N6 的宪法，措辞可以在 `render.py` 里变，
动作不许临时改——否则"解释器"会变成"圆场器"。

## 2 一次有界修复，三道闸门

修复动作只有一种：把**本轮陈述里编译出来的事实**并入知识库快照，重判一次。
"有界"= 只做一次。但真正的工作量在三道闸门上，少一道就会自欺：

| 闸门 | 防的是什么 | 触发时的动作 |
|---|---|---|
| 自证 | 本轮陈述断言的就是待判命题，并进去必然成立（`MustStop(T1)` 证明 `MustStop(T1)`） | `clarify`，要独立证据 |
| 禁修码 | 权限/时序/数值/值域类失败不许靠"并事实"绕过（等于让说话人给自己授权） | `refuse` / `clarify` |
| 次数 | 最多一次，且失败后明确降级 | 记录 `attempts` |

自证闸门还差一层的细化：`Occupies(T1,…)` 是**输入事实**，说话人报告它就是在提供证据；
`MustStop(T1)` 是**规则头**，断言它只是重复结论。所以判据是"陈述与命题同形 **且** 该谓词
是某条规则的头部"——只看同形会把正常的事实陈述也拦下来。

## 3 真实缺陷（这一阶段抓到的四个）

1. **数值任务缺参数被渲染成结论**：`under_specified` 的 `NOT_APPLICABLE` 走了
   "复算通过 → explain" 分支，于是"请尽量减少总延误"被答成"结论：不在语义范围内"，
   动作是 `explain` 而不是 `clarify`。修法：数值路线也过 `policy`。
2. **自证闸门首版过宽**：把所有"陈述与命题同形"都拦了，`Occupies` 这类正常事实陈述被判澄清。
   加上"必须是规则头"的判据后正常。
3. **知识库里那条规则其实被拒收了**：`MustStop(t) :- SignalColor(s,"red")` 的头变量 `t`
   未在体内正向绑定，`RuleStore` 用 `R1201` 拒收，规则库是空的，场景却"跑过了"。
   修法：①规则改成 `MustStop(t) :- AtSignal(t,s), SignalColor(s,"red")`；
   ②`build()` 遇到 error 级诊断直接抛，**不允许"空库跑通"**。这类假通过比报错危险。
4. **`Decision.verdict` 是 `str` 子类**，`str(Verdict.ENTAILED)` 得到 `"Verdict.ENTAILED"`，
   直接拼进文案会露出内部枚举名。改为统一取 `.value`。

## 4 评测：8 个端到端场景

`bench/n6_scenarios.py` + `bench/explain_runner.py`：**8/8**。

| 场景 | 动作 | 说明 |
|---|---|---|
| s1 超速成立 | explain | 库里无速度事实 → 并入本轮陈述 → 重判 ENTAILED，`attempts=1` |
| s2 未超速 | explain | 同路径，结论 REFUTED |
| s3 自证 | clarify | `MustStop` 是规则头，不能自己证明自己 |
| s4 域外 | refuse | `signature`：不猜 |
| s5 缺时刻 | clarify | `unbound`：问「占用起始时刻」 |
| s6 数值可答 | explain | 附独立复算 2/2 |
| s7 数值缺参 | clarify | 列「时间范围/决策变量/约束出处」 |
| s8 占用陈述 | explain | `Occupies` 是输入事实，允许入库后重判 |

## 5 一个诚实的边界

**越权在 `answer()` 层不可达**。v0.1 的编译器只能表达"说话人自己的陈述"，问不出
"另一个主体知不知道"，所以 `permission` 路径只能由 Gate 直接触发（N3 已实测 30/30）。
这一点写进 `N6-K1`，并用单元测试（monkeypatch Gate）单独钉住"permission 必拒答"。

## 6 测试

新增 `tests/test_explain.py`（14 项）：策略优先级 4、渲染 3、场景 4、越权 1、其余 2。
全量：**1187 passed, 0 failed, 5.26 s**（N5 阶段 1173，+14）。

---

# N7 实施：G2 门槛评估（A5 vs A3）

## 1 问题

不是"谁更准"，而是：**把 TSRL 换成一堆等价结构化记录，结果会不会一样？**
若一样，这套复杂度就白付了；若不一样，不一样的地方必须能逐条指出，且不能是
"我方多拒了几条所以看起来更准"。

## 2 配置

- **A3**：与 A5 **共用同一套 N4 编译层**，推理只做字面匹配（命题在事实集合里出现即
  `ENTAILED`，否则 `NOT_APPLICABLE`）。这是对基线最有利的设置——否则比的是"会不会解析中文"。
- **A5**：N2 六态守门 + N3 双时间/主体 + N5 数值复算。
- 90 条样本、同一套金标准、`bench/score.py` 同一套口径。

## 3 结果（`outputs/g2_report.md`，由 `bench/g2_runner.py` 生成）

| 配置 | 覆盖 | 选择性风险 | FAR | FRR | UNKNOWN 判对 |
|---|---|---|---|---|---|
| A5 | 40.00% | **0.00%** | 0/18 | 3/27 | **18/18** |
| A3 | 36.67% | 45.45% | 0/18 | 9/27 | 0/18 |

关键补充口径：`score.far` **只统计"金标准 REFUTED 被放行"**。本课题真正要消灭的是
"金标准 UNKNOWN/CONFLICT 被说成成立"，它不在 FAR 里，单独数：

> **越界放行：A5 0/24，A3 15/24。**

A3 的 15 条分布：B3 双时间 9 条（未获知/未来事实当已知）、B4 冲突 6 条（冲突双方都当成立）。

## 4 G2 判定

| 判据 | 结果 |
|---|---|
| 增益可解释 | ✅ 错误类型集中且可归因：时间与主体维度，非解析失败（两者共用解析层） |
| 非靠拒答换取 | ✅ A5 覆盖率 40.00% **高于**基线 36.67%，拒答集中在"本该不知道/本该拒"的样本 |
| 适用范围 | ⚠️ 仅 B1/B3/B4/B5。**B2 未实现**，A5 的 FRR 3/27 全部来自 B2 |

## 5 B2 是真空，必须写清楚

容量/最小间隔/拓扑检查**尚未编码**，B2 的 15 条被标 `unsupported`。所以：
"A5 vs A3 在 B2 上打平"是假象——**两边都不会**。

## 6 威胁与效度

样本自造且同源、单族 15 条（Wilson 区间宽）、变体是改写而非分布外、A3 是模型化基线、
单一标注人。因此结论只能写成"在自建 90 条基准上的受控对比"，不能写成"优于工程实践"。

## 7 测试

新增 `tests/test_g2.py`（6 项），锁**方向性结论**而非小数：A5 越界放行为 0、选择性风险为 0、
UNKNOWN 全对、覆盖不低于基线、B2 必须如实标 `unsupported`、基线必须在越界放行上露馅
（否则说明对照没设好）。

全量：**1193 passed, 0 failed, 5.25 s**（N6 阶段 1187，+6）。

---

# N8 结构约束检查器（B2 补洞）

## 1 为什么要先补这块

N7 的 G2 报告里，B2 家族 15 条全部标 `unsupported`——这是全工程唯一一个"自己知道不会"的家族。
A5 的 FRR 3/27 全部来自这里，覆盖率的 40.00% 也被它拖住。用户要求"先完善已有内容再继续"，
那么最该完善的就是这个已知真空，而不是再开新模块。

## 2 先做的四件小事（N4 遗留项）

| 遗留项 | 处理 |
|---|---|
| 「不必停车」会被抽成正向 `MustStop`（N4 §9 标为最危险误译） | 新增 `negated()`，三个模板在命中否定标记时返回 `NOT_APPLICABLE` + `negation` 码 |
| `kmh` 无词边界，`skmh` 会被当单位 | 正则加 `(?<![a-z])…(?![a-z])` |
| 区段只支持两个字母 | 放宽为 `[A-Z]\d?`（`A1—B2` 可用） |
| 时刻只支持 `hh:mm` | 增 `10点30分` / `9时` |
| `_num` 死代码 | 删除 |

否定这条值得多说一句：**它不改正向断言，而是拒绝作答**。因为 TSRL 没有否定断言构造
（D-19「否定即失败」），"不必停车"无法表达成事实；抽成正向 `MustStop` 等于把禁止说成义务，
这是这类系统最不可接受的错误。宁可拒答。

## 3 N8 实现

`src/tfm/check/`：

- `core.py`：`CheckResult(kind,status,codes,proof,note,value)`、四类检查、`check_text`
- `__init__.py`：导出 `check_text / CheckResult / CHECKS`

四类的判定要点（详见 `docs/N8_DESIGN.md` §3）：

- **容量**：半开区间 + **全程扫描求峰值**（只做两两比较会漏掉三条叠加）
- **间隔**：按起始时刻排序比相邻；证据里报 `compared` 对数，区分"全合规"与"没比较"
- **拓扑**：无向边（`frozenset`），已知边为空时报 `unbound` 而不是"不存在"
- **单位**：`80 m/s = 288 km/h`，重点是**不静默按 km/h 解读**

三值映射是**约定**：容量违规记 `CONFLICT`（互斥），其余记 `REFUTED`（否证）。
这张表写死在 `core.py` 顶部，改它必须同时改文档与口径。

## 4 真实结果

| 集合 | 结果 |
|---|---|
| B2（bench 内 15 条） | **15/15**（状态/诊断码/数值全对） |
| 留出集（8 条，手算） | **8/8**（含 2 条控制组） |
| G2 复评 | 覆盖率 **40.00% → 56.67%**，FRR **3/27 → 0/27**，选择性风险仍 **0.00%**，越界放行仍 **0/24** |

留出集两条控制组（"T1 速度 132…是否超速"、"请尽量减少总延误"）都正确落到 `none`，
说明本层没抢 N4/N5 的题。三条反直觉边界（等于不算不足、`C—B` 与 `B—C` 同边、
40 m/s 换算后超 24）全部通过。

## 5 接入 `answer()`

顺序变成 `数值 → 结构 → 编译 → 守门`。结构放在编译前，是因为容量/拓扑题里也含
"占用""区段"字样，会让 N4 的 `occupy` 模板误命中并报 `unbound`。新增 `route="check"`
与 `render_check`（把峰值、比较对数、申报边/已知边写进答复，便于核对）。

## 6 测试

新增 `tests/test_check.py`（24 项）：容量 6、间隔 4、拓扑 3、单位 3、边界 4（含全角括号、
确定性、控制组 3 条）、接入 3。`tests/test_g2.py` 的 `test_b2_declared_unsupported`
改为 `test_b2_has_a_real_checker`——从"承认没实现"翻成"必须真的实现"，
它同时也是一条真空检测。

全量：**1227 passed, 0 failed, 5.61 s**（N7 阶段 1193，+34：结构检查 24 项、否定与规模保护 7 项、策略表 2 项、G2 真空检测改写 1 项）。

## 7 诚实边界（比结果重要）

**检查器是看过 B2 种子之后写的**，所以 in-bench 15/15 的证据力很弱；留出集 8/8 也由同一人编写。
更麻烦的是：区间算术没有第二条独立代码路径可交叉验证（N5 靠的是复算器）。
真要提升证据等级，需要 (a) 整数端点事件扫描与递归分治两版互验，(b) 由他人写的留出集。
这两件都没做，如实记在 `docs/N8_DESIGN.md` §6。

其余限制：不吃双时间视图（越权主体也能算出冲突）、容量只支持常数、只比相邻间隔、
不做路径连通性、区间只认 `[lo,hi)` 写法。

---

# N9 TSWM 三性质的可执行检验

## 1 为什么下一步是它

N8 之后 G2 只剩 B6（通用能力）一个"靠拒答通过"的空白，而 B6 本就不该塞进交通语义。
按 §20.4，理论线有三条"拟证明的性质"。把它们变成可失败的检查，比再开一个业务模块有用得多：
它同时给论文提供"我检验了什么、什么还不能说"的边界。

## 2 实现

`src/tfm/theory/properties.py`：

- `leakage_trials(store, rules, ontology, goal, *, agent, as_of)`：三扰动（抹掉/改值/追加未来事实）
- `closure_trials(store, rules, *, extra)`：增量=全量、加事实不减少、前件在库、`prove` 回证
- `safety_trials(*, capacity, pool, depth, baseline)`：穷举路径 + 独立采样峰值交叉核对
- `Trial(name, ok, detail)` / `summarize`

`bench/property_runner.py` 跑真实模块，写 `outputs/n9_report.md`。

## 3 真实结果

**46 项检验，0 反例**（P1 38：16 基线 + 19 抹掉 + 1 改值 + 1 追加 + 1 区分力；P2 5；P3 3）。P3 穷举容量 1 的 3 步路径 27 条。

## 4 五个自查错误（全部在检验侧，实现侧 0 缺陷）

| # | 症状 | 真因 |
|---|---|---|
| 1 | 增量"漏解" | 用 `Fact.key` 当新键，入库前是空串 → `delta={""}` |
| 2 | 派生事实"无法回证" | `prove` 返回 `success`，我读 `.ok` |
| 3 | 38 条路径"漏检" | 池内同名列车，N8 按名合并是**对的**，是我的采样 oracle 错 |
| 4 | 增量漏 T1 结论 | 没 warm-up，基线不在不动点（增量求值的前提） |
| 5 | 改值扰动从未执行 | 参数是 AST `Num`，`isinstance(arg, float)` 恒 False，静默跳过 |

两条教训写进设计文档：

- **静默跳过比报错危险**——一个从没跑过的检验项，"通过"是假的。所以每个 `Trial.detail`
  必须写"比了几条、扰动了几个、路径几条"。
- **检验器自己必须可被反驳**。`tests/test_theory.py` 里放了三处变异测试：假守门器（不看
  `t_known`）、假检查器（永远说合规）、假前件（不在库），三者都必须被报失败。没有这三条，
  "46 项 0 反例"就只是安慰。

## 5 测试

新增 `tests/test_theory.py`（11 项）：泄漏 4（含区分力自检与 `_bump_value` 触达 AST）、
闭包 3（含孤立前件）、安全 3（含变异检测与同名合并）、汇总 1。

全量：**1238 passed, 0 failed, 5.43 s**（N8 阶段 1227，+11）。

## 6 不能说的话

- 不能说"证明了信息不泄漏"——只在 16 个夹具上扰动过；
- 不能说"最小模型正确"——只做了样本内一致；
- 不能说"约束全局安全"——只枚举了加占用这一种转移。

能说的是：在这批有限样本上，三条性质都没有找到反例；检验器本身通过了变异测试。

---

# N10 统一主张抽象（`Claim`）

## 1 做了什么

`src/tfm/semantics/`：`Claim` + 四个适配器（`from_compiled` / `from_decision` /
`from_numeric` / `from_check`）+ `profile(claims)`。不新增诊断码，不改任何判定。

## 2 为什么

N4/N2/N5/N8 四处的"结论"形状不同（`status` vs `verdict` 枚举、`diagnostics` vs `codes`、
证据是事实键还是证明字典），导致"一共拒了多少、为什么拒"无法直接统计，只能按模块分别数再手工相加。

## 3 统一过程中查出的三个真问题

1. `space` 一码两义：N2 指"值域外"（能力缺口），N8 指"容量/间隔/拓扑冲突"。⇒ 分类必须结合 `status`，只看码会分错。
2. `CONFLICT` 不能并入 `capability`：它是"答出来了——知识互相矛盾"。实测 6 条（B2 3、B4 3），并入会让"表达能力不足"从 14 虚增到 20（+43%），而该做的不是扩模板，是找人裁决数据。⇒ 新增 `conflict` 类。
3. 写文件踩坑：PowerShell 单引号字符串里的 `` `r`n `` 不转义，被原样写进 Python 源码造成 `SyntaxError`；改用 Edit 工具修。

## 4 实测（90 条样本，A5 全栈）

| 类别 | 条数 | 占比 |
|---|---|---|
| 已判定 `determined` | 45 | 50.00% |
| 证据不足 `evidence` | 15 | 16.67% |
| 表达能力不足 `capability` | 14 | 15.56% |
| 输入不足 `input` | 7 | 7.78% |
| 知识冲突 `conflict` | 6 | 6.67% |
| 越权 `authority` | 3 | 3.33% |

按家族：B1 12/0/3/0/0、B2 12/3/0/0/0、B3 6/0/0/0/9、B4 3/3/0/0/6、B5 12/0/0/3/0、B6 0/0/11/4/0
（列序：已判定/冲突/能力/输入/证据）。

## 5 测试

新增 `tests/test_claim.py`（26 项）：状态校验、11 个码→类映射、契约码全覆盖、优先级、
`conflict` 单列、四个适配器保真、`profile` 计数与占比、**逐样本一致性**（90 条适配前后 `status`
与 G2 的 A5 判定完全一致）。

全量：**1264 passed, 0 failed, 5.56 s**（N9 阶段 1238，+26）。

## 6 不能说的话

- 不能说"失败原因已经闭环"——只把已有诊断码归了类，没有新增任何诊断能力；
- 不能说"conflict 已被处理"——6 条只被**标记**，裁决要人做；
- 不能说"统一层零成本"——`Claim.evidence` 仍是异构类型（事实键元组 / 证明字典），程序化消费要判类型。

---

# N10b G2 补强：A4 消融（把增益归因到部件）

## 1 为什么补

自检发现：原先只有 A5 与 A3′，"A5 更好"不能说明**好在哪**——A3′ 连推理机都没有，
任何带规则推理的引擎都会赢。手册 §20.7 的 A4 正是为堵这个洞。

## 2 做了什么

`bench/g2_runner.py` 新增 `predict_a4`：同一编译层 + 同一推理机（`prove`），关掉
独立验证、双时间/主体视图、结构检查器、数值复算（事实入库不传 `agent/t_valid/t_known`）。
报告与 G2 判定表全部改为三配置，并新增 §6 归因段、§7 口径声明。

## 3 结果（90 条，真实运行）

| 指标 | A3′ | A4 | A5 |
|---|---|---|---|
| 覆盖率 | 36.67% | 50.00% | 56.67% |
| 选择性风险 | 45.45% | 33.33% | 0.00% |
| 越界放行 | 15/24 | 15/24 | 0/24 |
| FRR | 9/27 | 3/27 | 0/27 |
| UNKNOWN 判对 | 0/18 | 6/18 | 18/18 |

**引擎本身一条越界都没减少**（15→15）；减少它的是独立验证与双时间（15→0）。
B2 的 +6 覆盖来自"多了检查器"，不是"表示更好"。
B5 上 A5 与 A4 逐样本完全一致——独立复算在这批样本上**没有被考到**，不能声称其价值。

## 4 测试

`tests/test_a4.py`（8 项）：B2 覆盖为 0、B3 泄漏 ≥9、B4-02 冲突吞并被放行、B4-04 越权放行、
"引擎不减少越界放行"、A5 在每个轴不劣于 A4、A4≡A5 于 B1/B5、A3′ 在 B5 上为 0。

## 5 口径纠正

原 A3 改称 **A3′**：它共用 TSRL 编译层、只把推理退化为字面匹配，实质是"A4 去掉推理机"，
**不等价手册 A3**（LLM + JSON + 等价检查）。因此本仓库现有结果**不能**支持
"TSRL 表示优于 JSON"——JSON 组尚未建立。这条写进了报告 §7，防止后续论文误引。

---

# N11 外部真实数据接入（首版：国标谓词表）

## 1 数据源

`docs/_sources/T_ITS 0293.1-2025 …通用定义.txt`（团队资料，真实文件）。范围：§6.1–6.4 + 附录 B.2（轨道交通）。

## 2 做了什么

- `bench/ingest_standard.py`：按标题定位章节、拼跨行定义、跳过页码噪声、兼容全角括号，
  抽出 **53 条**（去重 51 谓词），每条带 `source`+`line`+原文 → `bench/standards/its0293_1_rail.jsonl`。
- `src/tfm/ingest/standard.py`：`Term`、`load_terms`、`to_claim`、`audit`、`conflict_candidates`、
  `citation_ok`、`normalize`。外部条款一律先成 `Claim(origin="ingest")`，证据是 `文件:行号`。
- `bench/ingest_runner.py`：本地词表从**三处自动汇总**（夹具本体签名、夹具原子、编译层产出），
  再与国标对照，产出 `outputs/n11_report.md` / `n11_detail.json`。

## 3 结果

- 回溯校验 **53/53**（`文件:行号` 附近确实出现该谓词名）。
- 本地 16 谓词：**已对齐 3**（`HasTrainSpeed`/`IsTrack`/`IsTrain`）、**自造 13**、**本体漂移率 81.25%**。
- 标准有本地无 **48**；其中 **5 个只在附录 B.2、正文未定义**。
- 冲突候选（机器）：`IsTrain` 两处定义、`IsSwitch` 两处定义、`LetDispatchingCommand(2)` vs
  `LetDispatchingCommandIssued(4)`（主体「调度员」vs「控制中心」，有无时刻）。
  人工另补：`IsTrack`/`IsTrackSegment` 粒度、三个"控制中心"命名并存。

## 4 顺带查出的本地缺陷（登记为 D-20）

`Occupies` 在夹具本体是**二元**，编译层产出**三元** `Occupies(T1, Section_BC, 10)`。
"编译产物→规则链"的路径上二元规则头匹配不上三元事实，**规则会静默不触发**。
B1 只查 claims 不跑推理，所以此前未暴露。修它需同步动夹具、规则与 N8 区间语义，本轮不动，
用测试 `test_local_has_an_internal_arity_inconsistency` 钉住。

## 5 测试

`tests/test_ingest.py`（16 项）：规模、逐条可回溯、无页码污染、跨行定义拼接、
附录条目、元数解析、重复定义、附录独有、合成 audit、真实本地词表、内部不一致登记、
冲突候选、归一化、Claim 证据。

全量：**1288 passed, 0 failed, 5.47 s**（N10b 阶段 1272，+16）。

## 6 不能说的话

- 不能说"已接入国标"——只接了谓词表，规则条款、单位、类型都还没有；
- 不能说"本体与国标一致"——漂移率 81.25%，只能说"命名部分沿用"；
- 不能说"冲突候选已处理"——5 条候选全部待人工裁决。

---

# N12 · 占用签名修复（D-21）与编译→规则链路闸门

日期：2026-12-18　设计稿：`docs/N12_DESIGN.md`

## 1 修 D-20

`Occupies` 的三元/二元分裂（夹具二元、编译层三元）导致**规则静默不触发**。
按职责拆成两个签名，D-21 取代 D-20：

```
Occupies(Train, Track)                    # 时点态：此刻在区段上，规则头用的就是这个形状
Occupancy(Train, Track, Float, String)    # 占用窗 [起,止)，半开；止未知 = "open"
```

编译器「T1 自 10:00 起占用区段 B—C」现在产出三条事实、两条 claims：

```
fact Occupies(T1, Section_BC);
fact Occupancy(T1, Section_BC, 10, "open");
fact SectionState(Section_BC, "occupied");
```

止参数用 String 是刻意妥协：要能装下 `"open"`（与 `SectionState(..., "occupied")` 同风格），
代价是止时刻不能直接参与算术。**不猜数字**是 N4 已有的原则（缺起始时刻不默认填 0），这里沿用。

## 2 三处签名分裂一并消掉

| 位置 | 旧 | 新 |
|---|---|---|
| `bench/gate_runner.py` `SRC_SPEED`/`SRC_COMPLIANT` | 只有 `Occupies/2` | 补 `Occupancy/4` 声明 |
| `bench/n6_scenarios.py` `KB_OCCUPY` | `Occupies(Train, String, Float)` 三元 | `Occupies/2` + `Occupancy/4` |
| `bench/reference.py` `SIGNATURES` | `Occupies: 3` | `Occupies: 2` + `Occupancy: 4` |

## 3 新增链路闸门 `tests/test_chain.py`（7 项）

- 正例：编译产物能入库 → 132>120 且在区段上 → `SpeedWarning(T1)` **必须**被推出 → 守门器 `ENTAILED` 且带证明步；
- 反例：去掉 `Occupies/2` 只留 `Occupancy/4` → 规则不触发，守门器答 `UNKNOWN`（不是 `REFUTED`）；
- 反例：80<120 → 规则不触发但可反证 `REFUTED`；
- **静态对账**：扫 `bench/*.py` 的 `relation`/`functional` 声明，编译器产出的谓词元数必须落在声明集合内；
- 占用窗止未知必须是 `"open"`，不得是数字。

静态对账是这轮真正的防线：不跑推理，只做签名对账，**任何**样本被评测之前就能抓住同类漂移。

## 4 测试与指标

| 项目 | 数值 |
|---|---|
| 全量测试 | **1295 passed / 0 failed / 6.95 s**（N11 阶段 1288，+7） |
| B1（bench 内） | 15/15（样本重建后） |
| 留出集 | 9/10（H8 缺速度触发词，已知限制不变） |
| N6 场景 | 8/8 |
| G2 A5/A4/A3′ 覆盖率 | 56.67 / 50.00 / 36.67 %（**不变**） |
| G2 选择性风险 | 0.00 / 33.33 / 45.45 %（**不变**） |
| 本体漂移率 | 81.25%（13/16）→ **82.35%（14/17）** |
| `gold_sha256` | `459a3ebb…` → `d2f69f07…` |

G2 三配置完全不动，说明这是纯签名修复、没有偷偷改实验结论；漂移率上升是新增自造谓词
`Occupancy` 的直接后果，如实记录、不修饰。

## 5 已知限制

1. `Occupancy` 目前**只入库、不参与规则**——没有任何规则的体里出现它（缺"当前时刻"绑定）。
   容量/间隔检查仍走 N8 的自然语言路径（从题面正则取 `[10,20)`），KB 里的占用窗与 N8 的区间
   仍是两条未打通的路径。
2. 止参数是 String，将来要参与算术必须先做 `"open"`/数值的分流解析。
3. 静态对账只扫 `bench/*.py` 的 `relation`/`functional`，不覆盖 `class { ... }` 成员声明与文档示例。

## 6 不能说的话

- 不能说"占用语义已经贯通到容量检查"——KB 里的窗还没进 N8；
- 不能说"规则层已经能做区间推理"——`Occupancy` 还没进任何规则体；
- 不能说"漂移率下降了"——它从 81.25% 升到 82.35%。

---

# N13 · 把占用窗接进结构检查（KB 路径）

日期：2026-12-18　设计稿：`docs/N13_DESIGN.md`

## 1 缺口

N8 的 `check_text` 只吃题面文字（正则抠 `T1 占用 [10,20)`），看不见知识库里已经存在的
`Occupancy/4`。同一件事两份真相，正是 D-20 的成因，这次主动接通。

## 2 实现

新增 `src/tfm/check/kb.py`，**复用** `core` 的区间算术（`EPS`/`_overlaps`/`_peak`）：

```
occupancy_windows(store, section=None)          # 4 元 Occupancy → {列车: (起, 止)}，未知端点 None
check_capacity_kb(store, *, section, capacity)   # CONFLICT / ENTAILED
check_gap_kb(store, *, section, min_gap)         # REFUTED / ENTAILED
```

四条铁律（全部有测试）：端点未知不判；跨区段不混算；映射与 core 一致；元数不对的事实忽略。

## 3 语料同步

B2 三条容量/间隔样本的知识块从 `fact Occupies(T1, Section_BC, 10.0);`（已不存在的三元签名）
改为 `fact Occupancy(T1, Section_BC, 10.0, 20.0);` 两谓词形态。
`input_sha256` `cf9dfcbc…` → `5aaef5fc…`；`gold_sha256` 不变（`d2f69f07…`）。

## 4 测试（`tests/test_check_kb.py`，14 项）

读窗/过滤/忽略三元；三类结论（CONFLICT、ENTAILED、REFUTED）；不许放行三例
（open 端点、单窗、多区段未指定）；**两条路对照** B2-01/02/03 三方一致 3/3；
**三段贯通** 编译 → 入库 → 容量检查必须 `NOT_APPLICABLE` 且列出 open 窗。

## 5 真实结果

| 指标 | 数值 |
|---|---|
| 全量测试 | **1309 passed / 0 failed / 10.66 s**（N12 阶段 1295，+14） |
| B2（bench 内）/ 留出集 | 15/15 / 8/8（未变） |
| KB 路径 vs 文本路径 | **3/3 一致**，且都等于金标准 |
| 端点未知探针 | `NOT_APPLICABLE`（`unbound`），未判窗口 `T2` |
| G2 A5/A4/A3′ 覆盖率 | 56.67 / 50.00 / 36.67 %（**不变**） |
| `outputs/n8_report.md` | 新增 §4「KB 路径对照」；`n8_detail.json` 增 `kb_compare`、`kb_open_probe` |

## 6 不能说的话

- 不能说"检查器已经用上知识库"——`explain`/`Gate` 仍不调用 `check_*_kb`，它现在只是"可被调用"；
- 不能说"容量约束来自标准"——容量/间隔值仍由调用方传参；
- 不能说"支持跨区段路径"——只处理单区段。

## 7 下一步

把 `check_*_kb` 接进 `explain.answer`：诊断码为 `space` 且库里有占用窗时走 KB 路径，文本路径降为兜底。



---

# N14：把 KB 检查接进 `explain.answer` 主流程

D-22（本轮新增）：结构题的"数据来源"必须可审计——每条容量/间隔答案的 trace 里带
`check:source=kb` 或 `check:source=text`，且**库里有该区段的占用窗时以库为准**。

## 1 改了什么

| 文件 | 改动 |
|---|---|
| `src/tfm/explain/answer.py` | 新增 `_kb_check`/`_CAP_RE`/`_GAP_RE`；`_answer_check(text, *, store)` 先定 kind 再试 KB；trace 记来源；clarify 用 `r.note` 当问句 |
| `src/tfm/check/core.py` | `_ASKS_GAP` 意图优先：明问"最小间隔"时先问间隔，避免被同句的"容量为 1"抢答 |
| `bench/n6_scenarios.py` | 新增 `KB_CAPACITY` 与场景 `s9-容量走知识库`（8 → 9 场景） |
| `tests/test_explain_kb.py` | 新增 7 项 |

## 2 顺手修的三处真缺陷（都是实测撞出来的，不是想象）

1. **数值层截胡结构题**：`"…至少间隔 2 个时间单位… 是否满足最小间隔？"` 被 `numeric` 判成缺参的
   `unit_convert` → 直接澄清，永远走不到间隔检查。现改为：数值层只是 `NOT_APPLICABLE + clarify`
   时，先让结构层表态。
2. **`verify()` 键缺失崩链**：`unit_convert` 分支硬取 `p["expected_s"]`，遇缺参直接 `KeyError`。
   改 `.get` + "换算所需输入齐全" 失败检查。**注意**：没有对 `NOT_APPLICABLE` 一律短路——
   `under_specified`/`none` 两类拒答本身也要被核对，短路会让 B5 独立复算从 15/15 掉到 12/15（实测）。
3. **容量题吞掉间隔题**：`check_text` 固定顺序把"容量为 1。……至少间隔 2……是否满足最小间隔"
   判成容量题，答非所问。改为意图优先，两类各算各的，只是谁先回答。

## 3 真实结果

| 指标 | 数值 |
|---|---|
| 全量测试 | **1316 passed / 0 failed**（N13 为 1309，+7） |
| `explain_runner` | **场景 9/9 通过** |
| `check_runner` | B2 15/15；留出 8/8；KB 对照 3/3；端点探针 `NOT_APPLICABLE` |
| `numeric_runner` | 状态+数值+诊断 15/15；**独立复算 15/15** |
| 9 个 bench runner | 全部 `exit=0` |
| G2 三配置 / 漂移率 | 56.67 / 50.00 / 36.67 %、82.35%（14/17）——均未变动 |

同一句间隔题的三条路径：不传库 `explain/REFUTED/source=text`；库里两窗相接
`explain/REFUTED/source=kb`；库里留足空档 `explain/ENTAILED/source=kb`。

## 4 不能说的话

- 不能说"系统已经会用知识库做推理"——只有容量/间隔两类结构题读库，`Gate` 与规则体仍不读 `Occupancy`；
- 不能说"库里 open 就一定是未知"之外更强的话——区间代数未做（`[10,open)` 与 `[20,30)` 必然交叠这类可推结论没实现）；
- 不能说"意图判断可靠"——`_ASKS_GAP` 是关键词启发式。

---

# N15：时点投影——规则真正吃上占用窗（决策 D-23）

## 1 问题

N12 的 D-21 把 `Occupies/2` 定为时点态、`Occupancy/4` 定为占用窗。N13/N14 让检查器和
回答层读窗，但**规则体一条都没用上窗**：规则头只认 `Occupies(t,tr)`，库里只有 4 元区间事实，
于是"有窗、有规则、规则不触发"。规则语言里也没有"当前时刻"可绑定。

## 2 决策 D-23：投影而非改写

绑定放在**进推理之前**（`src/tfm/knowledge/project.py`），不给规则语言加时钟变量。
理由：加时钟就要立刻引入区间代数、粒度、时区语义，风险远大于收益；而投影只需一条规则——
"在 `as_of` 这一刻，哪些窗是真实的"。

- 半开区间 `From ≤ as_of < To`；
- 止端 `"open"` **不投影** + 诊断 `unbound`；
- 派生事实写进 `snapshot()` 副本，原库不动；带 `kind="derived"`/`source="projection"`/`evidence`/`t_valid`；
- 不给 `as_of` 就**不投影**（不设默认时刻）。

接入：`Gate(..., project=True)`，`Gate._view` 先投影再裁剪；`Gate.last_projection` 留审计。

## 3 真实结果

`examples/04_temporal_projection.py` 实跑（`Busy(Section_BC) :- Occupies(t,s)`，
窗 `Occupancy(T1, Section_BC, 10, 20)`）：

| as_of | 窗处置 | 派生 | 判定 |
|---|---|---|---|
| 9.0 | outside | 0 | UNKNOWN |
| 10.0 | projected | 1 | **ENTAILED** |
| 15.0 | projected | 1 | **ENTAILED** |
| 19.999 | projected | 1 | **ENTAILED** |
| 20.0 | outside | 0 | UNKNOWN |
| 不给 | 未投影 | 0 | UNKNOWN |

止端 open 的窗查询 → `UNKNOWN` + `unbound`。

| 指标 | 数值 |
|---|---|
| 全量测试 | **1328 passed / 0 failed**（N14 为 1316，+12） |
| 9 个 bench runner | 全部 `exit=0` |
| `check_runner` §5 投影探针 | 5 行，与上表一致 |
| G2 三配置 / 漂移率 | 56.67 / 50.00 / 36.67 %、82.35%——未变动 |

## 4 不能说的话

- 不能说"系统已支持时序推理"：投影是**单点快照**，`总是/存在` 这类跨时刻问题答不了；
- 不能说"周期占用已支持"：运行图式的重复窗没做；
- 不能说"投影没有成本"：每次判定重投影一次，事实量大时需要缓存或增量；
- 不能说"容量/间隔也走投影"：那两条仍各自读窗，结论一致但实现有两处。

---

# N16：占用窗只留一份读取实现（决策 D-24）

## 1 问题

N13 的 `check/kb.py::occupancy_windows` 与 N15 的 `knowledge/project.py` 各写了一遍
"读 `Occupancy/4`"，对"非数值端点"各有各的判法，而且前者只返回 `{列车:(起,止)}`，
**丢掉了"这窗是 open 还是 malformed"**。这是 D-20 的同一种坏味道。

## 2 决策 D-24：单一读取 + 状态外显

新增 `src/tfm/knowledge/windows.py`：`Window(train, section, start, end, fact, state, args)`，
`state ∈ {ok, open, malformed}`；`read_windows` 是唯一读取实现；`occupancy_map` 提供检查层要的
`{列车:(起,止)}`。`check/kb.py` 的 `occupancy_windows` 降为转调，`project.py` 改为循环 `Window`。

## 3 真实结果

`bench/check_runner.py` 新增 §6「读窗一致性」探针，四类窗逐条对照：

| 列车 | 读取层状态 | 检查层读到 | 投影层处置 | 一致 |
|---|---|---|---|---|
| T1 | ok | [10.0, 20.0] | projected | ✅ |
| T2 | ok | [18.0, 23.0] | outside | ✅ |
| T3 | open | [12.0, None] | open | ✅ |
| T4 | malformed | [None, 30.0] | malformed | ✅ |

**逐窗一致 4/4**；全量 **1335 passed / 0 failed**（N15 为 1328，+7）；
9 个 runner 全部 `exit=0`；G2 与漂移率未变动。

## 4 不能说的话

- 不能说"占用窗已经完全统一"：区间算术仍分在 `check/core.py`（文本路径）与 `check/kb.py`（KB 路径）两处；
- 不能说"多段占用已支持"：同列车同一区段的多条窗会被 `occupancy_map` 压成最后一条；
- 不能说"读取有索引"：仍是全表扫描。

---

# N17：同车多段按段算（决策 D-25）

## 1 问题（会产出错答案，不是"不知道"）

`occupancy_map` 是 `{列车: (起, 止)}`，同车同区段多段占用时后段覆盖前段。
`T1 [10,20)` + `T1 [15,25)`、容量 1 的场景被算成峰值 **1** 并判 `ENTAILED`——
明明两段同时占着。这类错答案比 `UNKNOWN` 危险：它带着峰值、区间、证明，看起来很有底气。

## 2 决策 D-25

- `windows.py` 增 `windows_by_train`（`{列车: [窗…]}`）与 `segments`（`Segment(label=train#n, …)`，只收两端为数）；
  `occupancy_map` 降级为"存在性查询专用"，docstring 写明会丢段。
- `check/kb.py`：`_precheck` 返回**段**；容量按段数峰值；间隔只比较**不同列车**的相邻段（同车连续作业不计违规）。
- 证明里的标识从 `T1/T2` 变为 `T1#1/T2#1`（对外可见的契约变化，测试已同步）。

## 3 真实结果

`bench/check_runner.py` §7 同车多段探针：

| 情形 | 判定 | 明细 | 期望 | 结论 |
|---|---|---|---|---|
| 同车两段交叠，容量 1 | CONFLICT | peak=2 | CONFLICT / peak=2 | ✅ |
| 同车两段相接，容量 1 | ENTAILED | peak=1 | ENTAILED / peak=1 | ✅ |
| 同车分段间隔 0，要求 2 | ENTAILED | compared=0 | ENTAILED / 不比较同车 | ✅ |
| 混编 T1#2 → T2#1 间隔 1 | REFUTED | compared=1 | REFUTED / 比 1 对 | ✅ |

**4/4**；全量 **1346 passed / 0 failed**（N16 为 1335，+11）；9 个 runner 全部 `exit=0`；
G2 与漂移率未变动。

## 4 不能说的话

- 不能说"间隔检查已完备"：只比较**排序相邻**的段，三段嵌套时会漏比一对；
- 不能说"支持上下行"：同区段双向占用仍当作同区段竞争；
- 不能说"段标签稳定"：标签来自库内顺序，重排会变（只用于展示，不参与判定）。

---

# N18：间隔检查改全跨车对（决策 D-26）

## 1 问题（又是"确定地答错"，不是"不知道"）

N17 的间隔检查只比"按起点排序后的相邻段"。布局 `T1[10,30)`、`T2[12,14)`、`T3[16,18)`
里只比 (T1,T2)、(T2,T3)，**T1 与 T3 从不"相邻"**，于是这一对没比较，
而 T1 整段占着、T3 在 16–18 进来，判成 `ENTAILED`。
另一个毛病：`actual = b.start - a.end` 在库内顺序颠倒时符号会翻。

## 2 决策 D-26

- 比较集合：**全部跨车段对**（去掉同车对，D-25 不变），`compared` 记实际比较数；
- `actual` 与库内顺序无关：`b.start >= a.start ? b.start - a.end : a.start - b.end`；
- 交叠时 `actual` 为负 → 必然违规（物理含义正确）；
- 证明新增 `pairing: "all-cross-train"`，报告可自证口径。

代价：`O(n²)`；单区段段数在个位数到十几，可接受。

## 3 真实结果

| 情形 | 判定 | 明细 |
|---|---|---|
| 同车两段交叠，容量 1 | CONFLICT | peak=2 |
| 同车两段相接，容量 1 | ENTAILED | peak=1 |
| 同车分段间隔 0，要求 2 | ENTAILED | compared=0 |
| 混编 T1#2→T2#1 间隔 1 | REFUTED | compared=2 |
| 嵌套 A[10,30)/B[12,14)/C[16,18) | REFUTED | compared=3（含 A–C） |

**5/5**；全量 **1352 passed / 0 failed**（N17 为 1346，+6）；
9 个 runner 与 4 个示例脚本全部 `exit=0`；G2 与漂移率未变动。

## 4 不能说的话

- 不能说"间隔检查已完备"：仍不分上下行、仍用调用方给的阈值、未做扫描线优化；
- 不能说"交叠与间隔不足能区分"：两者共用 `space` 诊断码；
- 不能说"能跑大规模"：`O(n²)`。

---

# N19（D-27）阈值来源可审计

## 1 问题

`check_capacity_kb(store, section=..., capacity=1)` 里的 `1` 没有任何出处：既不是标准值，
也没记来源。下游会把"随手给的数"读成"标准规定"，这与手册 §20.6 的评测契约冲突。

## 2 先查语料，结论是"取不到"

逐份核查 `docs/_sources/` 五份 T/ITS 0293 原文（E1）：

| 检索 | 命中 | 性质 |
|---|---|---|
| `HasTrainCapacity` | 0293.1 L510、0293.2 L676 | **车**的容量 |
| `HasTruckCapacity` | 0293.1 L370 | **车**的容量 |
| 容量（其余） | 0293.4 L710 | "容量充足时应批准路径调整"，定性 |
| 间隔 | 0293.3 L263/L314 | 消息交互的"最大/最长答复间隔" |

**没有**区段容量、**没有**最小追踪间隔的数值条款。所以"从标准抽值"这条路本来就不通，
不是没做完。硬凑（拿 `HasTrainCapacity` 当区段容量）会造出有出处但错误的数，比没有更糟。

## 3 决策 D-27

新增 `src/tfm/check/limits.py`：`CAPACITY_PRED="HasSectionCapacity"`、
`GAP_PRED="HasMinHeadway"`、`Threshold(value, source, note)`，优先级
**调用方 > 题面 > 库 > 无**；`check_capacity_kb` / `check_gap_kb` 的阈值参数改可空，
`proof` 增加 `capacity_source` / `min_gap_source` / 说明字段；无来源一律
`NOT_APPLICABLE` + `unbound`，**不默认 1**。`explain` 在题面没给数时先问库，库里也没有才回落。

多条事实取 max 并说明条数——但要讲清方向：容量取大致使更宽松、间隔取大致使更严格，
所以这不是"保守"，只是"确定"。真正要稳妥应改成"并存即拒判"（列入下一步）。

## 4 真实结果

`bench/check_runner.py` → **阈值来源 5/5**，`exit=0`；B2 15/15、留出 8/8、KB 3/3、端点未知
`NOT_APPLICABLE` 均未回退。全量 **1365 passed / 0 failed**（N18 为 1352，+13）。

## 5 不能说的话

- 不能说"阈值来自标准"：标准里没有这两个数，本单元只是把来源**标清楚**；
- 不能说"取 max 更安全"：方向相反，见上；
- 不能说"能答'容量是多少'"：`explain` 只支持"够不够/是否违反"，取值问句仍答不上；
- 不能说"漂移率改善了"：新增两个谓词是**本地扩展**，未纳入夹具词表，漂移率仍 82.35%
  （若纳入将升到 84.21%，故不纳入）。

---

# N20（D-28）占用窗的方向

## 1 问题

`Occupancy/4` 没有方向。于是"上行 T1 与下行 T2 在 `[10,20)` 同时占用、容量 1"被判
`CONFLICT`，"反方向相邻 0.5、要求间隔 2"被判 `REFUTED`——两条都是**确定性错答案**，
和 D-26 的嵌套漏判同类。

## 2 不改签名的理由

改 5 元会动冻结题面 → `input_sha256` 变 → 30 条夹具与 G2 三配置全部作废重跑。
方向是**附加事实**而非窗属性，用独立谓词承载即可，代价降到"多一条事实"。

## 3 决策 D-28

`src/tfm/knowledge/direction.py`：`Travels(Train, Section, "up"|"down")`；
`direction_of` / `directions` / `classify`。四条约定：默认关闭；开启＝复线假设
（容量按方向、间隔只比同向，`proof` 标 `assumption`）；缺方向即 `direction_unknown`
拒判；非法值 `direction_malformed` 拒判。单线不支持，必须关掉开关。

## 4 真实结果

`bench/check_runner.py` → 方向 **6/6**，`exit=0`；B2 15/15、留出 8/8、KB 3/3、阈值来源
5/5 均未回退。报告 §9 记录了"默认旧行为不变"与"开启后假违规消失"两件事。
全量 **1377 passed / 0 failed**（N19 为 1365，+12）。

## 5 不能说的话

- 不能说"支持单线/双向共用轨道"：开关打开即等于复线；
- 不能说"方向来自标准"：`Travels` 是本地扩展，标准只给了 `Occupancy` 类占用的概念；
- 不能说"`explain` 能听懂上行/下行"：题面路径尚未接方向；
- 不能说"漂移率变了"：`Travels` 未进夹具词表，仍 82.35%。

---

# N21（D-29）阈值冲突就拒判

## 1 问题

N19 对"库内同区段多个不同值"的规则是取 max。文档当时已承认：容量取大更宽松、间隔取大更严，
方向相反——那就不是"保守"，只是"确定地选一个"。本单元改为拒判。

## 2 决策 D-29

`limits.resolve(..., on_conflict="refuse")`：值去重排序；1 个值 → `kb`；≥2 个 → `conflict`
（`value=None`，note 列出所有值）；显式 `"max"` 才回到旧行为。`check_*_kb` 增加
`threshold_policy`，冲突时给 `NOT_APPLICABLE` + **`threshold_conflict`**（不再是 `unbound`）。
`explain/policy.py` 登记 `threshold_conflict → clarify` 并纳入 `PRECEDENCE`。

## 3 真实结果

报告 §8 扩到 8 行并 **8/8**：冲突 → `None/conflict/NOT_APPLICABLE`；冲突 + 调用方 → `caller`；
冲突 + 显式降级 → `3/kb`。其余 B2 15/15、留出 8/8、KB 3/3、方向 6/6 未回退，`exit=0`。
全量 **1385 passed / 0 failed**（N20 为 1377，+8）。

## 4 踩到的坑（值得记）

写测试时以为"库里给两个值、题面不给值"能测出冲突，结果 `explain` 直接 `refuse`，
措辞是"谓词或句式未实现"——因为 `check_text` 要有题面数值才认成容量题，于是这个冲突在
文本路径上**根本到不了**。两件事都改了：码登记为 `clarify`（说"数据有矛盾，请指明"，
而不是"我不会"），并把"文本路径触不到"写进 HANDOFF §9 与 N21 §7，没有假装已接通。

## 5 不能说的话

- 不能说"`explain` 已能报阈值冲突"：只到 API 层，文本路径到不了；
- 不能说"冲突里能挑出更可信的值"：现在只看值是否不同，不看来源/时间；
- 不能说"取 max 已删除"：作为显式降级仍在，`read_threshold()` 这个兼容接口也仍取 max。

---

# N22（D-30）无值也能认出容量/间隔题

## 1 问题

N19 的"题面 > 库"和 N21 的"冲突要问清"在 `explain` 上是**死代码**：`check_text` 要求题面
出现 `容量<数字>`/`间隔<数字>`，题面不给值就 `kind="none"`，直接落到编译层判"谓词或句式
未实现"。实测："区段B—C是否满足容量约束？"（库里有 `HasSectionCapacity(Section_BC,1)`）
得到的是"我不会"，而不是"峰值 2 超过容量 1"。

## 2 决策 D-30

只改意图识别，不动算法：`_ASK_MARK`（是否/够不够/满足/违规…）+ 关键词同时出现才算意图；
无值时返回 `NOT_APPLICABLE + unbound`，note 写明"题面未给容量值/间隔值"。值由 `_kb_check`
去库里取，取不到再退回文本路径问人。

要求"问句标记"是为了不抢编译层的活：陈述句（"列车容量是 500 人"、"本系统容量充足"）
不该被检查层接管。

## 3 真实结果

`bench/n6_scenarios.py` 扩到 11 条，`explain_runner` **11/11**、`exit=0`：
s10（题面无值、库给 1）→ `explain`，trace `check:kind=capacity → check:source=kb`；
s11（库里 1 与 3）→ `clarify`，码 `threshold_conflict`。
全量 **1392 passed / 0 failed**（N21 为 1385，+7）。

## 4 不能说的话

- 不能说"能理解任何容量提问"：词表识别，"这条线撑得住两列车吗"认不出；
- 不能说"误判为零"：`满足` 既是问句标记也常出现在断言里，靠数值分支先行化解，仍是风险点；
- 不能说"拓扑/单位也不必给值"：只做了容量与间隔两种意图。

---

# N23（D-31）本体对齐台账

## 1 问题

82.35% 有歧义：它是"找不到**同名**"，不是"没有对应**概念**"。`IsSection` 对 `IsTrackSegment`、
`Speed` 对 `HasTrainSpeed` 都是只差名字。审稿人一问"这 82.35% 里有多少只差名字"，原来答不上。

## 2 决策 D-31

`bench/standards/alignment.json` 17 条，每条 `local/arity/standard/verdict/clause/line/
evidence/note`，判定四档：`same`（3）/`rename`（2）/`partial`（2）/`absent`（10）。
`src/tfm/ingest/alignment.py` 做三种自检：证据行核对、与本地词表覆盖核对、与标准元数核对。
三个口径并列给出：原始 82.35%、严格（same+rename）70.59%、宽松（+partial）58.82%。

## 3 顺带查明

- `Speed` 与 `HasTrainSpeed` 是同一概念的两个名字（夹具用一个、编译层用另一个）——本地自身
  没统一，与 D-20/D-21 同类；
- `Limit` 主体三方不一致：`gate_runner` 用 `Limit(Track,…)`、`n6_scenarios` 用 `Limit(Train,…)`、
  标准 `HasSpeedLimit` 的主体是"位置"。故判 `partial`，改名必须先统一主体。

## 4 真实结果

`ingest_runner` → `exit=0`，报告新增 §2.5，含逐条台账与三口径表；
自检三行全部"通过"（证据行、元数、覆盖）。全量 **1402 passed / 0 failed**（N22 为 1392，+10）。

## 5 不能说的话

- 不能说"漂移率已降到 70.59%"：那是**改名潜力值**，夹具与编译器仍是本地名，现状仍 82.35%；
- 不能说"台账证明了语义等价"：`check_evidence` 只证明名字出现在那一行，等价是人工判断；
- 不能说"已按台账改名"：改名会动冻结样本与 G2 三配置，是独立迁移单元（N23 §6 已写明）。

---

# N24（D-32）第一条改名落地：IsSection → IsTrackSegment

## 1 先查原文，发现标准自身不一致

0293.1 L768 写 `IsTrackSegment(x)：表示x 为轨道区段`；0293.4 L714 却写 `∧IsSection(y)`，
且 0293.4 通篇没有 `IsTrackSegment`。也就是说本地原来的 `IsSection` 跟的是 0293.4，
"82.35% 漂移"里混着标准自己的命名不统一。本轮按**术语部分（0293.1）**对齐——
术语部分是定义名字的地方，推理部分只是举例。这条事实固化为测试
`test_standard_series_is_internally_inconsistent`。

## 2 决策 D-32

`IsSection/1` 不是手写谓词，是编译器按 §6.2 d) 从 `class Section` 自动生成的
（`src/tfm/tsrl/ontology.py:293` 的 `f"Is{st.name}"`）。所以改名只改类名：

- `bench/gate_runner.py` 的 `SRC_KNOWN`：`class Section` → `class TrackSegment`，`State(Section,…)` 同步；
- `tests/test_n3_view.py` 的 `SRC`：同上；
- 实体常量 `Section_BC` / `Section_XY` **不变**——那是题面数据标识，不是本体词。

## 3 判据：零行为变化（逐条实测）

| 判据 | 实测 |
|---|---|
| 冻结样本哈希 | `input` / `gold` 与 `FROZEN.json` 逐位一致（`5aaef5fc…` / `d2f69f07…`） |
| G2 三配置 | 56.67% / 50.00% / 36.67%，FAR 0/18、FRR 0/27、UNKNOWN 18/18，全同 |
| 全量测试 | 1404 passed / 0 failed（1402 + 2 项新增） |
| 台账自检 | 证据行、元数、覆盖 三项全部通过 |

## 4 数字变化

`same` 3→4、`rename` 2→1、`partial` 2、`absent` 10；原始口径漂移 82.35%→**76.47%**；
严格 70.59%、宽松 58.82% 不变（`same` +1 与 `rename` −1 都在严格口径内，总数不变）。

## 5 顺带修掉一个会"假绿"的自检

`check_all.ps1` 原来直接 `python -m pytest`：`pwsh -File` 子进程里 `python` 解析到
`D:\dev\miniforge3\python.exe`（无 pytest），**pytest 没跑**，脚本却读到上一轮遗留的
`outputs\p2_junit.xml` 报"全部通过"。本轮实际撞上（第一次跑就假绿）。修法三条：
①按 `$env:DOUBAO_PYTHON` → `python` → `py -3` → 常见 conda → 本机沙箱 python 逐个试 `import pytest`；
②跑前删旧 junit；③pytest 退出码 + 报告时间双重确认。修后实测 `TOTAL=1404 FAIL=0`、`exit=0`。

## 6 不能说的话

- 不能说"漂移率已解决"：76.47% 仍然很高，`Speed`/`Limit`/`Rain` 未动，10 个 `absent` 全都是自造；
- 不能说"改名证明两概念等价"：只证明了**这一条**改名后行为不变，没证明语义等价（人的判断）；
- 不能说"标准规定术语部分优先"：这是本项目的**约定**，标准没写谁对；
- 不能说"G2 不受影响是一般规律"：这一条能不受影响，是因为它只改名字；改动主体或元数就会动数字。
---

# N25（D-33）合并重名：Speed → HasTrainSpeed

## 1 一个概念两个名字

编译器产 `HasTrainSpeed(T1,132)`，而 `bench/gate_runner.py` 的规则写 `SpeedWarning(t) :- Speed(t,s)…`，
`property_runner`、`test_gate`、`test_theory`、`test_n3_view` 也都在用 `Speed`。
这与 D-20 是同一类隐患：名字对不上，规则就**静默不触发**，而单点测试全绿。
`tests/test_chain.py` 当年是靠"自己把谓词换成 HasTrainSpeed"绕开的（注释原话是"这样这条链才有意义"），
即链路测试能过是因为它躲开了不一致，不是不一致被修了。

## 2 决策 D-33

全库统一到编译器已在用的标准名 `HasTrainSpeed`（0293.1 §6.2 L506）。正则
`(?<!HasTrain)\bSpeed\(` → `HasTrainSpeed(`，共 46 处：test_gate 23、gate_runner 9、test_theory 7、
test_n3_view 4、property_runner 3。`SpeedWarning` 是另一个概念，未动；实体名与题面文本未动。

## 3 防退回

新增 `test_no_legacy_speed_alias_left_in_code`（扫 bench/tests/examples 的 .py）。
写的时候自己踩了一次：测试文件里出现字面量会自我命中，最后用字符串拼接构造模式、docstring 也不写该字面量。

## 4 真实结果与一个反直觉发现

| 指标 | N24 后 | N25 后 |
|---|---|---|
| 本地谓词 | 17 | **16** |
| 原始口径漂移 | 76.47%（13/17） | **75.00%（12/16）** |
| 严格口径漂移 | 70.59%（12/17） | **75.00%（12/16，变差）** |
| 宽松口径漂移 | 58.82%（10/17） | **62.50%（10/16，变差）** |

原因：那条重名在严格口径里本来算一次"可无损改名"的红利（5/17 已对齐），合并后红利率与分母
一起消失（4/16）。结论：**漂移率同时受重名与总数影响，不能当唯一目标函数**；要不要合并只看语义。

## 5 零行为变化（实测）

冻结哈希 `input`/`gold` 与 `FROZEN.json` 逐位一致；G2 56.67/50.00/36.67 全同；编译产物仍是
`HasTrainSpeed(T1, 132)`；全量 **1405 passed / 0 failed**（N24 为 1404，+1 为防退回闸）；
9 runner + 4 示例全 OK，B2 15/15、场景 11/11、阈值 8/8、方向 6/6 未回退。

## 6 不能说的话

- 不能说"漂移率稳步下降"：严格与宽松口径这轮是**升的**（70.59→75.00、58.82→62.50），必须照实说；
- 不能说"改名/合并让系统更准"：这轮零行为变化，一个判定都没变；
- 不能说"重名问题彻底解决"：`Limit` 的主体三方不一致（Track / Train / 位置）仍在，那是语义问题；
- 不能说"test_chain 之前是假测试"：它测的东西是真的，只是**没覆盖**"夹具规则名与编译产物名不一致"这一层，现在由别名闸补上。

---

# N26 限速主体拆分（决策 D-34）

## 1 起因：一个名字，两个主体

`Limit` 同时表示"这个区段限 120"（挂位置）和"这趟车限 120"（挂列车）。探针实测：
编译"T1 速度 132 km/h，限速 120 km/h，是否超速？"得到 `HasTrainSpeed(T1,132)` + `Limit(T1,120)`，
而规则头按区段匹配 `Limit(tr, l)` → 新增事实为空、结论 **UNKNOWN**。
即**最典型的超速问句推不出任何结论**，而 B4-05 一直全绿，是因为夹具自己造的就是区段级事实。

## 2 改了什么

| 文件 | 改动 |
|---|---|
| `bench/gate_runner.py` | `SRC_SPEED`/`SRC_COMPLIANT` 改用 `SectionSpeedLimit`；夹具事实改区段级；顶部加 D-34 说明 |
| `src/tfm/compile/compiler.py` | `_p_speed` 补抽同句"限速 X"，追加 `Limit(tid, X)`（以前静默丢弃） |
| `tests/test_chain.py` | 拆 `SRC`（区段级）/`SRC_BOTH`（两类并存）；+3 条链测试；建 `LIMIT_TEXT` |
| `tests/test_gate.py`、`tests/test_n3_view.py`、`examples/01_compile_rail.py` | 同步改名 |
| `bench/standards/alignment.json` | 新增 `SectionSpeedLimit`（absent）、`Limit` 收窄为列车级（absent）、`_applied` 记两条 |
| `bench/ingest_runner.py`、`outputs/n11_report.md` | §2/§2.5/§4.5 文案与口径同步；条款误标更正 |

## 3 一次自我纠正：不能借道路的名字

第一版把区段级改名 `HasSpeedLimit`，理由是"标准里有这个词"。核原文后撤回：
`HasSpeedLimit(x,limit)` 在 **§5.4 道路交通管控**（L442，§5.4 起于 L425、§6 起于 L468），
轨道 §6（L469–595）通篇只有 `HasTrainSpeed`（L506），**没有任何位置级限速谓词**。
借道路名给轨道区段用 = 跨域借名，台账会凭空多一条 `same`，数字好看但结论是假的。

因此：轨道侧定名 `SectionSpeedLimit`（absent），并更正 N23 台账把 L442 误标为「6.3.3」的错误。

## 4 真实结果

| 指标 | N25 后 | N26 后 |
|---|---|---|
| 本地谓词 | 16 | **17**（`SectionSpeedLimit` 与 `Limit` 并存） |
| 台账 same/rename/partial/absent | 4/0/2/10 | **4/0/1/12** |
| 原始口径漂移 | 75.00%（12/16） | **76.47%（13/17）** |
| 严格口径漂移 | 75.00% | **76.47%** |
| 宽松口径漂移 | 62.50% | **70.59%** |
| 全量测试 | 1405 passed | **1409 passed / 0 failed** |

**回升不是进步**：N25 的 75.00% 把一条出处还标错的 `partial` 算进了"相关"；N26 拆开后两条都老实记
`absent`，分母也从 16 回到 17。数字上去、结论更诚实。

## 5 零行为变化（实测）

冻结哈希 `input`/`gold` 逐位一致；G2 56.67/50.00/36.67 全同；编译产物仍 `HasTrainSpeed(T1,132)`
（并多出 `Limit(T1,120)`，语义收窄为列车级）；测试 1405→1409（+3 链测试 +1 道路/轨道区分）；
`check_all.ps1` 全绿。

## 6 已知限制

两类限速并存时缺任一类事实就只能答 UNKNOWN（开放世界），`test_slow_train_makes_rule_silent_but_refuted`
因此从 REFUTED 变 UNKNOWN——已用 `test_missing_train_limit_degrades_refuted_to_unknown` 固化。
彻底解法是"限速来源封闭"（`LimitsClosed(位置)`），留作下一单元。编译器仍无法把题面限速挂到位置上。

## 7 不能说的话

- 不能说"超速链路已修好"：只修了"事实能被规则消费"，题面不给位置时仍挂列车级、且不能与区段级共存反证；
- 不能说"漂移率下降了"：76.47% 比上一轮 75.00% **更高**，且这是更诚实的结果；
- 不能说"`HasSpeedLimit` 是轨道标准谓词"：它在 §5.4，属道路交通；
- 不能把 `SectionSpeedLimit` 说成"对齐标准"：它是 `absent`，本地扩展。

---

# N27 限速来源封闭（决策 D-35）

## 1 问题：可反证与多来源不可兼得

N26 拆开限速后出现一个语义后果：`Limit(列车)` 与 `SectionSpeedLimit(区段)` 并存时，
"慢车不超速"从 REFUTED 退化为 UNKNOWN——缺一类事实，开放世界就不许反证。
这不是 bug，是开放世界语义的正确行为；缺的是**一个显式的封闭假设**。

## 2 三层结构（假设必须能回答问题："你凭什么说不成立"）

| 层 | 形态 | 作用 |
|---|---|---|
| 知识层 | 事实 `LimitsClosed(位置)` | 数据方声明"该位置限速已查全" |
| 适配层 | `tfm.knowledge.closure.closed_predicates()` | 校验位置存在、列车确实占用该区段，产出封闭谓词集合 |
| 判定层 | `Gate(closed={"Limit"})` | 仅当该谓词在视图中一条匹配都没有时，把"查不到"当"不存在" |

三条硬约束：默认空集（零行为变化）；不新增诊断码（记 `detail["closed"]`）；
"库里有、视图里被裁掉"（时间/主体）**绝不**当"不存在"。

## 3 为什么不把 `not Limit(t, _)` 写进规则

封闭性会变成规则作者的知识而不是数据方的声明，同一套规则换数据集就悄悄改语义；
且 `not` 在开放世界下等价于"推不出"，无法区分"查全了"与"还没查"。

## 4 真实结果

| 场景 | 封闭声明 | 结论 |
|---|---|---|
| 慢车 100、区段限 120，默认 | 无 | UNKNOWN（`evidence`，缺 `Limit` 事实） |
| 同上 + `LimitsClosed(Section_BC)` | 有 | **REFUTED**（`rule`，`detail["closed"]=["Limit"]`） |
| 声明写在 `Section_XY` | 作用域不符 | UNKNOWN（不越界生效） |
| 超速 132 / 区段限 120 | 有无皆可 | ENTAILED（封闭假设不参与） |
| `Limit` 事实存在但 `as_of` 前不可知 | 有 | 仍 UNKNOWN（不许把"看不见"当"没有"） |

回归：全量 **1424 passed / 0 failed**（1409 + 15）；G2 56.67/50.00/36.67 逐位不变；
冻结哈希一致；台账 17 条、76.47% 不变（`LimitsClosed` 是控制谓词，不进夹具本体）。

写代码时踩到一个真错：`tuple(f"..." + "...")` 把字符串拆成了字符，被
`test_closure_ok_path_yields_gate_kwargs` 抓出来——测试先行的价值就在这里。

## 5 已知限制

封闭假设未接进 `check_text` / `explain`（自然语言链路还不知道这件事）；
粒度只到区段、只对 `Limit` 生效；`LimitsClosed` 是数据方的承诺，系统只能记录不能验证。

## 6 不能说的话

- 不能说"反证能力已完全恢复"：只有声明封闭的位置才能反证，未声明处仍是 UNKNOWN；
- 不能说"封闭假设提升了准确率"：G2 一个判定都没变，这是**可用性**改进，不是精度改进；
- 不能说"系统能判断声明是否真实"：它只记录声明，无法验证数据方有没有漏报限速。

---

# N28 超速判定的知识库路径（决策 D-36）

## 1 问题：N27 的能力只对直接调 API 的人可见

用户问「T1 速度 132，是否超速？」走的是 `explain` → `check_text` → 正则路径。
题面缺限速时一律答"缺限速"——哪怕库里记着限速，哪怕数据方已声明该位置限速查全了。

## 2 决策

新增 `src/tfm/check/speed.py::check_speed_kb`，并接入 `explain._kb_check` 的 `speed_unit` 分支。

三条规则：

1. **题面给全就不进库**。题面速度和限速都有时走文本路径，库里不同的值不会变成冲突——
   否则"能答"会被改造成"拒答"。
2. **两类限速取更严者**。`SectionSpeedLimit(区段)` 与 `Limit(列车)` 都是必须满足的约束，
   同时存在取 min，两个值都记进 `proof`；同源多值仍是冲突（不取平均、不取大）。
3. **"没查到"与"确实没有"分开说**。缺限速时：未声明封闭 → 措辞"可能还有限速未录入"；
   已声明 `LimitsClosed(位置)` 且列车占用该区段 → 措辞"该位置不设限速，超速命题不适用"，
   `proof["closed"]=True`。两者都判 `NOT_APPLICABLE`+`unbound`，**都不判**成"没超速"。

## 3 真实结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1440 passed / 0 failed**（1424 + 16） |
| G2 三配置 | 56.67 / 50.00 / 36.67 逐位不变 |
| `explain` 场景 | 11/11 |
| 冻结哈希 | 一致 |
| 台账 / 谓词数 | 17 条 / 76.47%，不变 |

`examples/06_speed_qa.py` 三问实测：

| 问句 | 来源 | 判定 |
|---|---|---|
| 速度 132 + 限速 120 | `check:source=text` | REFUTED（超 12） |
| 速度 132（库有区段限速 120） | `check:source=kb` | REFUTED（超 12） |
| 速度 100、库已封闭且无限速 | `check:source=kb` | NOT_APPLICABLE（"该位置不设限速"） |

## 4 测试抓到的真错

第一版把**缺速度**和**同源多值冲突**写成同一个诊断码（都发 `threshold_conflict`）。
这两个含义完全不同：一个是"参数没绑上"（`unbound`，下游应追问），
一个是"数据自相矛盾"（`threshold_conflict`，下游应拒答）。
`test_missing_speed_is_reported_as_unbound` 把它抓了出来。

## 5 已知限制

只在 `explain` 接入，`check_text` 无状态行为未变；中文单位写法（"公里/小时"）未覆盖；
多段占用只取最严限速、没按时段配速（需要 N15 投影参与）；不校验封闭声明的真实性。

## 6 不能说的话

- 不能说"超速问题全部能答"：题面既无速度也无库记录时仍答缺值；
- 不能说"封闭声明让系统更准"：G2 一个判定都没变，这是覆盖面的改进；
- 不能说"多段占用已按实际通过时刻计算"：现在只取最严限速，这是保守近似。

---

## 2026-12-19 · N29 按时刻配速（D-37）

### 1 修改原因

N28 定位区段的方式是"该车占过的所有段，取最严限速"。一列车一天跑多段时，这会把**别处的约束当成此处的约束**：
T1 在 15 时只在 BC（限 120），25 时才进 XY（限 80），速度 100 —— N28 判 REFUTED（超速），依据是 XY 的 80。
问 15 时的超速，答案不该由 25 时那段的限速决定。这与 N26 修的"限速挂错主体"是同构错误，只是发生在时间维度。

### 2 修改内容

| 文件 | 改动 |
|---|---|
| `src/tfm/check/speed.py` | 新增 `OCCUPANCY_PRED`、`sections_at(store, train, at) -> (list, has_windows)`；`check_speed_kb(..., as_of=None, agent=None)`；`sections_of` 改为同时读 `Occupies/2` 与 `Occupancy/4`；`proof` 增 `as_of/sections/sections_source` |
| `src/tfm/explain/answer.py` | `answer` → `_answer_check` → `_kb_check` → `_kb_speed` 全线透传 `as_of`、`agent` |
| `src/tfm/knowledge/closure.py` | 占用校验并入 `Occupancy/4`（bug fix，见 §4） |
| `tests/test_speed_time.py` | 新增 13 项 |
| `examples/07_speed_by_time.py` | 同一问句四个时刻对照 |

定位优先级：显式 `section` > 覆盖 `as_of` 的占用窗 > `Occupies/2` 点态 > （不给 `as_of` 时）全部段取最严。
半开区间 `[start, end)`；`end` 非数值按"到未来"处理。

`as_of` 同时是可见性开关：进入即 `knowledge_view(store, agent, as_of)`，未获知／已过期／越权的事实不可见。

### 3 影响模块与测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1453 passed / 0 failed**（1440 + 13） |
| G2 三配置 | 56.67 / 50.00 / 36.67 逐位不变，FAR 0/18，FRR 0/27，UNKNOWN 18/18 |
| `explain` 场景 | 11/11 |
| 冻结哈希 | 未改动 |
| 台账 / 谓词数 | 17 条 / 76.47%，不变 |
| 接口 | `check_speed_kb` 新增两个关键字参数（默认 `None`，向后兼容）；`sections_of` 语义扩为双形态（返回值形状不变） |

`examples/07_speed_by_time.py` 实测（同一问句"T1 速度 100，是否超速"）：

| 时刻 | 所在区段 | 限速 | 判定 |
|---|---|---|---|
| 15 时 | BC | 120 | ENTAILED（不超速） |
| 25 时 | XY | 80 | REFUTED（超 20） |
| 5 时 | 无 | — | NOT_APPLICABLE `time`（"不在轨道上就谈不上超速"） |
| 不给时刻 | BC、XY | 80（取严） | REFUTED（保守口径，非修复） |

### 4 测试抓到的真错

`closure.closed_predicates(..., train=…)` 校验"该车是否占用该段"时只读 `Occupies/2`。
N29 的夹具只有 `Occupancy/4` 窗，于是封闭声明被判"不适用"，`LimitsClosed` 白声明。
`test_closure_still_works_with_time` 抓出。同类问题在 `sections_of` 也有（只读 `Occupies/2`，
导致"有窗没点态"的库被判成不占任何段，"多段取严"整条路静默失效）——两处一并按双形态修。

这类 bug 的共同点：**D-21 把占用拆成两种形态后，读取端没全部跟上**。只写正向用例发现不了，
必须写"只有窗、没有点态"的用例。

### 5 已知限制

自然语言时刻未解析（`explain` 只在显式 `as_of` 时走新路径）；端点非数值一律按到未来处理，无时间求解；
速度仍是单值无有效期；同刻多段取严但语义未与数据方确认；封闭粒度仍在区段级。

### 6 不能说的话

- 不能说"时序推理已实现"：只是"按给定时刻定位区段"，时刻从哪来没解决；
- 不能说"多段占用问题已解决"：默认（不给时刻）仍是保守取严，这是取舍不是修复；
- 不能说"准确率提升"：G2 一个判定都没变，没有样本用得上 `as_of`；
- 不能说"占用形态已彻底统一"：只修了 `sections_of` 与 `closure` 两处，其他读 `Occupies` 的地方未逐一排查。

### 7 顺带修正：性能护栏的测量方式（不是代码优化）

收尾跑全量时 `test_compile_and_load_10k_facts_under_1s` 偶发失败，单独跑必过。查了原因，不是 N29 引起的：

| 项 | 实测 |
|---|---|
| `compile_source`（10 000 事实 + 200 规则） | **0.85 s** |
| 入库 10 303 条语句 | 0.14 s |
| 合计 | 0.93 s（三次 0.87 / 0.93 / 0.98） |

`tests/test_perf.py` 模块 docstring 里这张表把 10 000 规模记成 **0.05 s**——已经差一个量级，不知何时起失真。
门槛 1.0 s 是按 0.05 s + 20 倍余量定的，如今余量只剩 5%，所以满负载跑全量就会被宿主机噪声顶穿。

处理：门槛改为 **1.5 s 且取 3 次最小值**，并把真实数字写回 docstring。**这是护栏不稳的修正，不是性能优化**——
编译为什么从 0.05 s 变成 0.85 s 没查，留作待办（见 HANDOFF §7）。不能写成"性能问题已解决"。

### 8 测试过程中修掉的三处真错

1. `closure.closed_predicates` 只认 `Occupies/2`，有窗无点态时封闭声明失效；
2. `sections_of` 同样只认一种形态，「多段取严」在有窗的库上静默失效；
3. 性能护栏阈值贴在实测值上，属于"假红"隐患（见 §7）。

---

## 2026-12-19 · N30 问句里的时刻（D-38）

### 1 修改原因

N29 收尾时自己写下的限制第 1 条：`explain` 只在调用方显式传 `as_of` 时才按时刻配速，
用户说「15 时是否超速」走不到那条路。**N29 的能力因此只对 API 调用者可见**。
这一单元补的就是"把「15 时」读成一个数"。

### 2 修改内容

| 文件 | 改动 |
|---|---|
| `src/tfm/explain/timeparse.py` | 新建：`TimePoint(hour, source)`、`parse_time`、`is_question` |
| `src/tfm/explain/answer.py` | `answer()` 在 `as_of is None 且是问句` 时自动填；`_answer_check` 增 `as_of_note`，trace 记 `time:as_of=15（题面「15 时」）` |
| `tests/test_time_parse.py` | 新增 23 项 |
| `examples/08_time_in_question.py` | 解析对照 + 同一问句四个时刻 + 参数优先 |

认的写法：`15 时`、`15点`、`15 时半`、`14:30`／`14：30`、`下午/晚上/傍晚 N 点`（+12）。
不认：`25 时`（24 小时制无此点）、`4 小时后`（"小"隔开）、`132 时`（三位数）、`三点`、`一点`。

刻度假设：库里时刻无量纲，夹具按**小时**写，故「15 时」→15.0、「14:30」→14.5。换算点只有这一个模块。

只在**问句**上生效：陈述句「T1 在 15 时占用 BC 段」里的 15 是内容不是语境，
拿它当 `as_of` 会顺手改掉 `knowledge_view` 的可见性（越权/未获知/过期事实被裁），属于越界。

### 3 影响模块与测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1476 passed / 0 failed**（1453 + 23） |
| `explain` 场景 | 11/11 |
| G2 三配置 | 56.67 / 50.00 / 36.67 逐位不变；FAR 0/18；FRR 0/27；UNKNOWN 18/18 |
| 冻结哈希 | 未改动 |
| 台账 / 谓词数 | 17 条 / 76.47%，不变 |
| 接口 | `answer()` 签名不变（`as_of` 仍是可选参数）；新增模块 `tfm.explain.timeparse` |

`examples/08_time_in_question.py` 实测（T1 在 8–12 时跑 BC 限 120、14–18 时跑 XY 限 80，速度 100）：

| 问句 | 判定 | trace |
|---|---|---|
| 「9 时是否超速？」 | ENTAILED | `time:as_of=9（题面「9 时」）` |
| 「下午 3 点是否超速？」 | REFUTED | `time:as_of=15（题面「3 点」）` |
| 「3 时是否超速？」 | NOT_APPLICABLE `time` | `time:as_of=3（题面「3 时」）` |
| 不写时刻 | REFUTED（保守取严） | 无 `time:` 行 |
| 题面 15 时 + `as_of=9` | ENTAILED | `time:as_of=9`（参数优先） |

### 4 写码时踩的错

1. `_apply_meridiem` 只往数字前看 2 字，而「下午 3 点」中间有空格 → `下午` 被截掉，
   `下午 3 点` 读成 3 时。改为前 4 字 + `rstrip()`。
2. 测试函数名写成 `test_source_is_kept_for growth_audit`（多了空格），pytest 收集直接 SyntaxError。
   这类低级错在 pytest 的报错里很显眼，但要记得**先看收集错误再看断言**。

### 5 已知限制

只覆盖超速链路（`check_capacity_kb`/`check_gap_kb` 没有 `as_of` 参数，容量/间隔题的"某时刻"仍答不了）；
不认中文数字、相对时间（"半小时后"）、日期、时区；「25 时」不认；一句里多个时刻只取第一个；
`3 点` 若无 `下午/晚上` 前缀会被当成 3 时（12/24 制歧义未处理）。

### 6 不能说的话

- 不能说"自然语言时间理解已实现"：只认几种固定写法；
- 不能说"时刻已贯通所有检查"：只贯通超速，容量/间隔没接；
- 不能说"准确率提升"：G2 一个判定都没变；
- 不能说"时区/夏令时已考虑"：完全没有。

---

## 2026-12-19 · N31 按时刻判容量（D-39）+ 撤销 N30 的一个错误前提

### 1 修改原因

两件事：

1. 容量只有"历史峰值"口径，回答不了"15 时这条线挤不挤"。峰值 2 与 15 时 2 列是不同问题，
   11 时 1 列更是峰值看不出来的。
2. **N30 的 24 小时上限是错的**。它按"钟点"理解时刻，拒绝 `25 时`；但本仓库 `bench/seeds.py`
   B3 场景自己就在写"区段于 0 时关闭，180 时恢复，D 于 210 时获知"——刻度是**无量纲小时**，
   `180 时` 合法。拿外部常识套本仓库刻度，结论必须撤回。

### 2 修改内容

| 文件 | 改动 |
|---|---|
| `src/tfm/compile/compiler.py` | 新增 `find_clock(text) -> (值, 原文)`（唯一实现）+ `_apply_meridiem`；`clock()` 改为委托；小时放宽到 1–4 位、不设 24 上限 |
| `src/tfm/explain/timeparse.py` | 删除重复正则，改为委托 `find_clock`；`TimePoint` 接口不变 |
| `src/tfm/check/kb.py` | `check_capacity_kb(..., as_of, agent)` + `_capacity_at`；`check_gap_kb(..., as_of, agent)` 只做可见性裁剪并记 `as_of_scope` |
| `src/tfm/explain/answer.py` | `_kb_check` 把 `as_of`/`agent` 传给容量、间隔分支 |
| `tests/test_capacity_at.py` | 新增 13 项 |
| `tests/test_time_parse.py` | 更正刻度口径（`25 时`/`180 时`/`210 时` 均为有效时刻） |
| `examples/09_capacity_at.py` | 峰值 vs 时刻对照 |

容量按时刻的端点规则与峰值口径**故意不同**：`[已知, 未知)` 覆盖 `as_of` 算占用（"此刻在不在"是确定的），
起点未知的畸形窗一票拒判。峰值口径要算"重叠多久"，止端未知就不能算，所以那里一律拒判。

间隔没有给瞬时语义：间隔是序列性质，`as_of` 只裁可见性，proof 里明写 `as_of_scope`。

### 3 影响模块与测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1492 passed / 0 failed**（1476 + 13 容量时刻 + 3 刻度更正） |
| G2 三配置 | 56.67 / 50.00 / 36.67 逐位不变 |
| `explain` 场景 | 11/11 |
| `check` 各档 | B2 15/15、留出 8/8、KB 3/3、阈值来源 8/8、方向 6/6、端点未知探针 NOT_APPLICABLE |
| 冻结哈希 | 未改动 |
| 台账 / 谓词数 | 17 条 / 76.47%，不变 |
| 接口 | `check_capacity_kb`/`check_gap_kb` 各增两个关键字参数（默认 `None`，向后兼容）；`clock` 语义微调（不再把 `132 时` 截成 32） |

`examples/09_capacity_at.py` 实测（T1 [10,20)、T2 [12,16)、T3 [18,26)，容量 1）：
11 时 → ENTAILED；15 时 → CONFLICT；30 时 → ENTAILED（0 列 + "记录完整"前提）；不问时刻 → CONFLICT（峰值 2）。

### 4 写码时踩的错

1. 测试里写 `Occupancy(..., 10, open)`：小写 `open` 被当成**变量**，`Fact.from_ast` 抛
   "事实必须是地面项"。开区间要用字符串 `"open"`。
2. 容量阈值谓词写成 `SectionCapacity`，实际是 `HasSectionCapacity`；间隔是 `HasMinHeadway`。
   写测试前先看 `check/limits.py` 的常量，别凭印象。
3. 阈值冲突用例造了重复的 `T2` 事实 → 视图中计数变成 2，与"未来知识不可见"的意图混在一起。
   自建 store，别在共享夹具上叠加。

### 5 已知限制

渲染层仍把容量 `CONFLICT` 说成"知识自相矛盾"（既有文案，改动会波及 B2 家族输出，未做）；
间隔无瞬时语义，"余量"（距前车离开多久/距后车到达多久）未做；无容量曲线、无区间最挤时刻；
"有窗但无人覆盖"判 `ENTAILED` 依赖"记录完整"前提，系统无法自证。

### 6 不能说的话

- 不能说"容量分析已时序化"：只加了一个时刻口径，没有曲线、没有区间最挤时刻；
- 不能说"间隔也支持按时刻判了"：`as_of` 在间隔里只裁可见性；
- 不能说"N30 的 24 小时规则是对的"：它错了，与本仓库 seeds 冲突，已撤销；
- 不能说"准确率提升"：G2 一个判定都没变。

---

## 2026-12-19 · N32 检查层结论措辞（D-40）

### 1 修改原因

容量超限的回答长这样：「检查：资源容量。结论：知识自相矛盾。」
`verdict_zh("CONFLICT")` 的这句话对**守门器**是对的（库里两条事实互相打脸），
但容量超限只是「同时占用超过容量」——库里数据完全一致。措辞错了，读的人会去查数据，
而不是去查调度。

同一处还藏着第二个问题：N31 的时刻口径为了兼容，把 `peak` 也填成 `count`，
渲染层只说"同时占用峰值 2"，把瞬时值说成了历史峰值。**数字对、说法错**。

### 2 修改内容

| 文件 | 改动 |
|---|---|
| `src/tfm/explain/render.py` | 新增 `_check_conclusion(res)`，按 `(kind, status)` 取措辞；`render_check` 用它替代 `verdict_zh`；时刻口径单独一行输出 `判定时刻 X 时同时占用 N 列…占用：T1[10,20)` |
| `tests/test_render_wording.py` | 新增 9 项 |
| `examples/10_wording.py` | 两种口径 + 间隔 + 守门器对照 |

**`verdict_zh` 一个字都没改**：守门器的 `CONFLICT` 仍是「知识自相矛盾」。
`test_gate_conflict_wording_is_untouched` 钉住。改检查层的措辞不能顺手改掉守门器的语义。

### 3 影响模块与测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1501 passed / 0 failed**（1492 + 9） |
| G2 三配置 | 56.67 / 50.00 / 36.67 逐位不变（G2 只看判定，不看文本） |
| `explain` 场景 | 11/11 |
| `check` 各档 | B2 15/15、留出 8/8、KB 3/3、阈值来源 8/8、方向 6/6 |
| 冻结哈希 | 未改动 |
| 台账 / 谓词数 | 17 条 / 76.47%，不变 |
| 接口 | 无 API 变化；只改文本 |

`examples/10_wording.py` 实测：
- 容量 1 超限 → 「同时占用超过容量，容量约束被违反」+「同时占用峰值 2…交叠：T1#1∩T2#1=[12,16)」；
- 15 时超限 → 同上首行 +「判定时刻 15 时同时占用 2 列…占用：T1[10,20)、T2[12,16)」；
- 间隔 3 不足 → 「存在间隔不足的占用对，间隔约束被违反」+「不足：T1#1→T2#1 实际 -8」；
- `verdict_zh("CONFLICT")` 仍为「知识自相矛盾」。

### 4 写码时踩的错

1. `examples/10_wording.py` 里用中文引号写进了 Python 双引号字符串（`print("== 1 …说"约束被违反"…==")`），
   直接 SyntaxError。中文语境里要引用词组统一用「」，不要用英文双引号。
2. 措辞测试一开始断言 `"峰值" not in text`，被说明行的「非历史峰值」打回——断言要盯具体句式
   （`"同时占用峰值"`），不要盯词根。

### 5 已知限制

只改检查层 breaker；守门器、数值层、拒答模板各有各的措辞，未统一（也不该硬统一）；
措辞不随 `capacity_source`（调用方/题面/库）变化，来源只在「说明」行；
历史产物 `outputs/*.md` 里的旧措辞保留，那是快照，改了就成了伪造记录。

### 6 不能说的话

- 不能说「解释层措辞已统一」：只统一了结构检查这一类；
- 不能说「CONFLICT 的含义改了」：语义没动，只是检查层不再借用守门器那句话；
- 不能说「准确率提升」：G2 一个判定都没变。

---

## 2026-12-19 · N33 间隔余量（D-41）

### 1 修改原因

间隔检查只答三值：满足 / 不满足 / 判不了。但调度真正问的是「后车还能提前多少」——
间隔 5 与间隔 3.1 在检查器眼里一样合法，实际一个富余 2、一个贴着门槛。

顺带暴露两处措辞问题：说明写「N 对**相邻**占用间隔不足」，而 N18 之后比的是**全部跨车对**；
`compared == 0` 时仍回「0 对跨车占用**均满足**间隔 3」——空真，一对没比却说"都满足"。

### 2 修改内容

| 文件 | 改动 |
|---|---|
| `src/tfm/check/kb.py` | 记录 `min_slack` / `tightest`；`compared==0` 改说「未作比较」；「相邻」→「跨车」 |
| `src/tfm/check/core.py` | 文本路径同步记录 `min_slack` / `tightest` |
| `src/tfm/explain/render.py` | 「最小余量 …（最紧：…）」「恰好卡在门槛，没有余地」「余量：无可比的对」；`_check_conclusion` 增零对分支 |
| `tests/test_gap_slack.py` | 12 项 |
| `examples/11_gap_slack.py` | 富余 / 卡门槛 / 不足 / 无定义 |

约定：余量＝实际−要求、**保留符号**；无对时 `None` **不是 0**；余量**不参与判定**（判定仍是 `actual < 要求 − EPS`）。

### 3 影响模块与测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1513 passed / 0 failed**（1501 + 12） |
| G2 三配置 | 56.67 / 50.00 / 36.67 逐位不变 |
| 冻结哈希 | 未改动 |
| 台账 / 谓词数 | 17 条 / 76.47%，不变 |
| 接口 | `proof` 增两个键；无破坏性变更（旧键 `violations` / `compared` 保留） |

`examples/11_gap_slack.py` 实测：+2（T1[10,20)、T2[25,30)）、0（T2[23,30)，恰好卡门槛）、
−1（T2[22,30)）、`None`（两段同属 T1，零对可比）。

### 4 写码时踩的错

1. `section` 参数要传 `Section_BC`，传 `BC` 会静默返回空窗——`occupancy_windows(s,"BC")` 是 `{}`。
   题面里的「BC 区段」由 `section_id()` 转成 `Section_BC`，但直接调 API 时必须写全名。
2. 方向谓词是 `Travels`，不是 `Direction`；且值要写成字符串 `"up"`，裸 `up` 会被当变量。
3. 文本路径的区间正则是 `T1 占用 [10,20)`，中间不能夹「B—C 区段」。
4. 先只改 KB 路径，导致文本路径没有 `min_slack`（`KeyError`）——两条路必须同时改，这是 D-20 的老病根。

### 5 已知限制

容量侧余量（还剩几列）未做；余量不含运行时分/停站等其他约束；文本路径只比排序相邻对，
嵌套布局下其 `min_slack` 会大于 KB 路径（N18 只修了 KB 路径，已记 §7）；不解释"受谁牵制"。

### 6 不能说的话

- 不能说「间隔检查已时序化」：余量是序列性质，与「某时刻的间隔」无关；
- 不能说「余量可用于加车决策」：它只说间隔还能压多少，不含容量与限速；
- 不能说「两条路的余量一致」：文本路径只比相邻对。

---

## 2026-12-19 · N34 容量余量（D-42）

### 1 修改原因

N33 给间隔补了余量，容量侧还只答"超没超"。"没超"里藏着两种状态：容量 3 峰值 2（还剩一列）
与容量 2 峰值 2（刚好满、再来一列就炸）。调度关心后者远多于前者，但检查器里它们一模一样。

### 2 修改内容

| 文件 | 改动 |
|---|---|
| `src/tfm/check/kb.py` | `_capacity_at` 与两个峰值分支各记 `slack = 容量 − 占用` |
| `src/tfm/check/core.py` | 文本路径同步记 `slack` |
| `src/tfm/explain/render.py` | 新增 `_capacity_slack_line`；峰值/时刻两条口径都追加余量行 |
| `tests/test_capacity_slack.py` | 11 项 |
| `examples/12_capacity_slack.py` | 超员 / 满员 / 有余量 / 双口径对照 |

约定：0＝满员（不是"没算"），负数＝超员量；跟着峰值/时刻/方向三个口径各自走，不跨口径比较；
容量来源不明时**不写 `slack`**；余量不参与判定。

### 3 影响模块与测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1524 passed / 0 failed**（1513 + 11） |
| G2 三配置 | 56.67 / 50.00 / 36.67 逐位不变 |
| 冻结哈希 / 台账 | 未改动 / 17 条、76.47% |
| 接口 | `proof` 增 `slack`；`render_check` 多一行 |

`examples/12_capacity_slack.py` 实测：容量 1 峰值 2 → −1；容量 2 → 0（满员）；容量 3 → +1
（注明不等于可加车）；容量 3 且 30 时 0 列 → +3（两个口径的余量不同，都正确）。

### 4 写码时踩的错

`_capacity_at` 里早已把 `peak` 填成 `count` 以兼容旧渲染，若直接按 `peak` 算余量会拿错值——
必须先确认口径（`as_of` 在不在 proof 里），再决定余量取 `count` 还是 `peak`。

### 5 已知限制

余量 ≠ 可加车数（需整段连续空位与运行时分）；不含空位的时间分布；时刻口径余量继承
"占用窗记录完整"这一前提；方向感知只给各方向最大峰值对应的余量，不按方向分别给。

### 6 不能说的话

- 不能说「可以再加 1 列车」；
- 不能说「容量利用率 66%」：余量是列数差，不是比率；
- 不能说「两个口径余量一致」；
- 不能说「容量检查已时序化」：时刻口径只说此刻几列，不预测未来。

---

## 2026-12-19 · N35 大模型侧输出契约（D-43）

### 1 修改原因

系统的判定、证据、限制**全部只存在于中文散文里**。上游大模型拿到一段话最多能复述；
要跨轮引用或喂给别的工具就得重新解析中文——而限定语是第一个被丢掉的，
于是「余量 1 列（不等于可加开一列车）」被读成「可以加一列车」。

### 2 修改内容

| 文件 | 改动 |
|---|---|
| `src/tfm/explain/answer.py` | `Answer` 增 `detail` 字段；新增 `_detail_of(res)`；`_answer_check` 三个返回点填 detail |
| `src/tfm/llm/__init__.py` | 包出口 |
| `src/tfm/llm/contract.py` | `ask_json` / `caveats_of` / `dumps` / `tool_schema`，`SCHEMA_VERSION="1.0"` |
| `tests/test_llm_contract.py` | 17 项 |
| `examples/13_llm_contract.py` | 结构 / 机器读 / 口径切换 / 幻觉防护 / 工具定义 |
| `src/tfm/README.md` | 标注 M11 只做了"输出契约"，不含模型调用 |

关键约束：文本与 detail **出自同一个 `CheckResult`**，不许各写一份（D-20 的老病根）。
`caveats` 由字段派生，不写死免责声明——写死的声明会和结论脱节。

### 3 影响模块与测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1541 passed / 0 failed**（1524 + 17） |
| G2 三配置 | 56.67 / 50.00 / 36.67 逐位不变 |
| 冻结哈希 / 台账 | 未改动 / 17 条、76.47% |
| 接口 | 新增子包 `tfm.llm`；`Answer` 增一个带默认值的字段（向后兼容） |

`examples/13_llm_contract.py` 实测：容量 3 峰值 2 → caveats = ["不等于可加开一列车", "容量取自题面"]；
容量 1 → ["这是容量约束被违反，不是知识自相矛盾"]；15 时容量 1 → 再增"按判定时刻计"；
ZZ 区段（库里没有）→ clarify + ["不能当成通过", "存在取值未知", "信息不足"]。

### 4 写码时踩的错

1. `Answer` 是 frozen dataclass，且既有代码全用**位置参数**构造九项；新增字段必须放在最后并带默认值，
   否则所有构造点静默错位。
2. 自己写测试时把「最小间隔 3，还剩多少余量」的预期 `min_slack` 写成 0，实际是 −11（12−20=−8，再减要求 3）——
   测试替我发现我对自己的语义记得不牢。
3. `json.dumps` 默认允许 `NaN`，产出的是非法 JSON；必须 `allow_nan=False` 并把 NaN/Inf 转 `None`。

### 5 已知限制

只覆盖 `route=check`；`gate` / `numeric` 路径 `detail` 为空（证明结构不同，未统一）；
无独立 JSON Schema 文件；caveats 是规则表，新增检查类型要手写条目；**未与任何真实大模型联调**。

### 6 不能说的话

- 不能说「接入了大模型」：本层不调用模型；
- 不能说「回答准确率提升」：没有 LLM 对照组，也没有评测；
- 不能说「有置信度」：没有概率输出，绝不编 `confidence`；
- 不能说「所有路径都能机器读」。

---

## 2026-12-19 · N36 对标与可验证推理最小评测集（D-44）

### 1 修改原因

先检索了同行做法（TransGPT·致远、TRIP/TRIP-Evaluate、TrafficGPT/UrbanLLM、CityBench、
UrbanGPT/ST-LLM/TPLLM、ERBench/ReasonMap），得到两个可用的判断：

1. 主流评测停在**选择题准确率**与**预测误差 MAE/RMSE**，两类指标都回答不了
   「模型有没有在不知道的时候硬答」；
2. TRIP-Evaluate 明确指出，进入"带指标规范测算"的任务群落后，因**缺乏可验证的逻辑溯源闭环**，
   准确率塌陷——这正好是本项目唯一专注的方向。

于是本轮不追预测与多模态，而是把"可验证"做成可测的四项指标。

### 2 修改内容

| 文件 | 改动 |
|---|---|
| `src/tfm/bench/verifiable.py` | 14 道构造题（容量/间隔/超速三族；10 可判 + 4 不可判）+ 四指标 + 字面基线 + Markdown 报告 |
| `src/tfm/bench/__init__.py` | 包说明（故意不 eager-import，保证 `-m` 入口干净） |
| `tests/test_verifiable_bench.py` | 10 项，含"指标必须能分辨坏系统" |
| `examples/14_verifiable_bench.py` | 逐题 + 四指标对照 |
| `docs/N36_BENCHMARK.md` | 对标表、差距矩阵、来源清单 |

标准答案由**构造**给出（`[10,20)` 与 `[12,16)` 必在 12–16 重叠），不由被测引擎计算，
避免"拿被测系统的输出当黄金答案"的自证循环——这一点借自 ERBench 的函数依赖思路。

### 3 影响模块与测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1551 passed / 0 failed**（1541 + 10） |
| 四指标（本系统） | 判定 1.0 / 拒判 1.0 / 幻觉 0.0 / 证据 1.0 |
| 四指标（字面基线） | 0.5 / 0.0 / 1.0 / 0.0 |
| G2 三配置 | 56.67 / 50.00 / 36.67 逐位不变 |
| 冻结哈希 / 台账 | 未改动 / 17 条、76.47% |

### 4 写码时踩的错

1. 中文双引号又写进了 Python 双引号字符串（`"只答"满足"的字面基线"`），SyntaxError；
   一律改「」。这是第二次，已属肌肉记忆问题。
2. `tfm/bench/__init__.py` 里 eager-import 子模块，导致 `python -m tfm.bench.verifiable`
   抛 RuntimeWarning；改为空 `__init__`。
3. 第一版用例表里 `spd-02` 同时写了 `expect` 和"解释里说应为另一个值"，自相矛盾；
   直接改成正确期望（36 m/s = 129.6 km/h > 120 → REFUTED）。

### 5 已知限制

题库仅 14 题、全在本机、只覆盖三族；不可判定只覆盖四种"信息不足"；
没有多轮、没有多模态、没有与真实 LLM 对接。**这不能与 TransGPT 的 TET 34.14 相比**——
题目不同、任务不同、规模差两个量级。

### 6 不能说的话

- 不能说「超过 TransGPT」；
- 不能说「幻觉率 0 所以不会幻觉」：4 道诱饵只覆盖信息不足，不覆盖语义误解；
- 不能说「这是交通大模型基准」：它是回归护栏级的最小集；
- 不能说「拒判率高就是好」：必须与判定正确率成对读。

---

## 2026-12-19 · N37 题库扩到 60 题、行为快照、逆序窗缺陷（D-45 / D-46）

### 1 修改原因

N36 的 14 题只证明了"指标能分辨"，证明不了覆盖面：没有拓扑族、容量只有一种形态、
时刻只有两个点、不可判定只有"缺参数"一类、且没有任何机制阻止"代码改了指标悄悄变"。
本轮扩到 60 题并加快照。

### 2 扩题时抓到的真缺陷（D-45）

写了一道"窗写反了"的题：`Occupancy(T2, Section_BC, 20, 10)`，期望判不出来，
实测 **ENTAILED**。根因在 `windows.py`：

```python
state = MALFORMED if start is None else (OPEN if end is None else OK)   # 旧
```

`20 > 10` 也是 `ok` → 进 `segments()` → 进 `_peak()`；`_peak` 对 `(20, 10)` 生成
`(10, −1), (20, +1)`，计数一度为 −1，那条占用等于不存在。**一条窗写反了，系统答"容量够用"。**

修法三处：`windows.py` 增 `INVERTED` 状态（坏窗仍出现在读取结果里，不静默消失）；
`kb.py::_precheck` 与 `_capacity_at` 各自显式拒判并点名 `T2 20→10`。
刻意把"写反了（要改）"与"端点未知（要补）"分成两句话。

### 3 修改内容

| 文件 | 改动 |
|---|---|
| `src/tfm/bench/verifiable.py` | 60 题（48 可判 / 12 不可判）、四族、分族指标、`snapshot()`、`--snapshot` |
| `src/tfm/knowledge/windows.py` | 新增 `INVERTED` |
| `src/tfm/check/kb.py` | 两个入口显式拒判逆序窗 |
| `tests/test_inverted_window.py` | 新增 10 项 |
| `tests/test_verifiable_bench.py` | 改 60 题口径，14 项 |
| `tests/test_bench_snapshot.py` | 新增 4 项 |
| `bench/verifiable_snapshot.json` | 新增（逐题 verdict / action / proof_keys） |
| `outputs/n37_verifiable.md` | 新报告；旧 `n36_verifiable.md` 删除 |

### 4 测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1569 passed / 0 failed**（1551 + 10 + 4 + 4） |
| 四指标 | 判定 1.0（48/48）/ 拒判 1.0（12/12）/ 幻觉 0.0 / 证据 1.0 |
| 分族 | 四族各自都是 1.0 / 1.0 / 0.0 / 1.0 |
| 字面基线 | 0.5625 / 0.0 / 1.0 / 0.0 |
| 冻结哈希 / 台账 / G2 | 未改动 |

基线从 0.5 变 0.5625 是**题目构成变了**（ENTAILED 占比 5/10 → 27/48），不是基线变聪明。
跨版本比数字必须先对齐题库版本——已写进 N37 文档。

### 5 踩的错

1. 第一版 60 题草稿里有 3 处我把期望写错了（`g11` 时刻间隔、`g12` 同段重叠、`c20` 逆序窗）。
   前两个是我的构造错，第三个是引擎错——**运气在于我逐题核对了构造，而不是"跑通就算数"**。
2. `_precheck` 里原来的 `unknown = [w for w in wins if not w.usable]` 会把逆序窗也归进
   "端点未知（open）"，note 直接说谎。已改成按 `state` 分别判断。
3. 试过把快照直接当黄金答案生成——不行，那等于用被测系统给自己出卷。快照的定位是
   **行为锚**（防漂移），不是**正确答案来源**；正确答案仍在 `CASES[*]["expect"]`，由构造给出。

### 6 已知限制

- 60 题仍全是人构造、全在本机、只覆盖四族；是护栏不是基准。
- 12 道不可判题里只有 2 道考"数据错"，其余 10 道考"信息不足"。语义误解型幻觉没测。
- 零长度窗（起 = 止）本轮未动，测试钉住现状。
- 没有多轮、没有真实 LLM 对接。

### 7 不能说的话

- 不能说「评测体系完备」「这是交通大模型基准」；
- 不能说「幻觉率 0 所以不会幻觉」；
- 不能说「0.5625 是字面匹配的真实水平」（基线是刻意造笨的对照）；
- 不能说「逆序窗问题已全面解决」（只修了止端 < 起端）；
- 不能说「超过 TransGPT」。

---

## 2026-12-19 · N38 澄清槽位与多轮收敛（D-47 / D-48）

### 1 修改原因

N37 的 12 道不可判题只会说"参数缺失"，且补上信息后没有下文——用户得把整句重打一遍。
真实工作流里，这种系统等于不可用：它可以拒绝，但不能继续。

### 2 修改内容

| 文件 | 改动 |
|---|---|
| `src/tfm/check/core.py` | `CheckResult.missing`（槽位三元组 slot/target/ask）；6 处不可判分支给出槽位 |
| `src/tfm/check/kb.py` | 9 处分支给槽位；修 `_precheck` 重建结果时**丢 missing** 的 bug（重造 CheckResult 只搬了 5 个字段） |
| `src/tfm/explain/render.py` | `render_slots()`：逐条编号，且把 `Section_BC` 显示成 `BC` |
| `src/tfm/explain/answer.py` | clarify 优先走槽位渲染；`_detail_of` 带 `missing` |
| `src/tfm/llm/contract.py` | 契约 1.0 → **1.1**，新增 `clarify` 字段与 `clarify_of()` |
| `src/tfm/llm/dialog.py` | 新增：`ClarifySession` / `supply` / `converse`；`SUPPLIABLE` 与 `NEEDS_LIBRARY` 两类槽位 |
| `src/tfm/bench/verifiable.py` | 两项指标 + 6 题 `supply` 定义；快照 schema → 2 |
| `tests/test_dialog.py` | 新增 14 项 |
| `examples/15_dialog.py` | 五个场景演示 |

### 3 测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1585 passed / 0 failed**（1569 + 14 dialog + 1 指标断言） |
| 澄清可回答率 | 1.0（12/12） |
| 补全收敛率 | 1.0（6/6，`n_suppliable=6` 显式报出） |
| G2 / 冻结哈希 / 台账 | 未改动 |

### 4 踩的错

1. `check_capacity_kb` / `check_gap_kb` 在 `_precheck` 失败时重建 `CheckResult`，
   只搬了 `status/codes/proof/note`，**把 `missing` 丢了**——症状是 5 道题澄清时不报槽位。
   修法是重建时显式 `missing=bad.missing`。教训：给 dataclass 加字段，所有"手动重建"的地方都要过一遍。
2. 注入句第一版写「BC 容量为 1」，少了「区段」二字 → 检查层认不出区段 → 退回文本路径 →
   **时刻口径静默失效**（问 15 时，答历史峰值）。已改为「BC 区段容量为 1」，并用测试钉住 trace。
3. 限速反过来：挂在列车上，写成「T1 区段限速 120」是错的。按槽位分叉措辞。
4. `converse()` 没捕获 `ValueError`，遇到须改库的槽位直接抛异常，而不是"停在澄清"。

### 5 已知限制

- 一次只补一个槽位；两个同时缺只问第一个。
- 补进来的值只校验"有没有数"，不校验"合不合理"（补 -3 会被当容量算）。
- 取数靠正则：`supply("2026 年 1 列")` 会取到 2026。
- 12 道不可判题里只有 6 道能靠对话救回来，另外 6 道必须改事实库。

### 6 不能说的话

- 不能说「已实现多轮对话」（只有一问一补一判）；
- 不能说「系统能自动补齐缺失信息」（只 5 个文本槽位，占用窗类拒绝）；
- 不能说「补进来的值经过校验」；
- 不能说「澄清/收敛率 1.0 说明交互友好或判得准」（分母 12 与 6，答案自己给）。


## N39 口径审计：单位与端点开闭（D-49 / D-50）

### 1 起因

N37 扩题库时写了一道 `T1 占用 (10,20]` 的题，系统回「缺占用区间」，还弹澄清要求补第二条窗——
用户明明给了两条。查明是正则只认 `[a,b)`，另外三种写法一条都匹配不上，
两条窗剩一条，于是「写法不同」被当成「信息缺失」。

同一轮里另一件事：`HasTrainSpeed(T1, 30)` 没写单位，系统一律按 km/h 读，
`proof` 里一个字不提这个假设。若原始是 30 m/s（108 km/h），结论会从「未超」翻成「超」。

两件事是同一个病：**把默认值冒充成事实**。

### 2 做了什么

- D-49：`Interval(lo, hi, lc, rc)` + 四括号正则；`_peak` 从事件序改为按覆盖判定；
  `proof` 增 `bounds`；非半开写法在 note 里点名。残缺括号（`[0,5`）不补全，按「读不出来」处理。
- D-50：`semantics/caliber.py` 的 `audit_speed`——已声明按声明换；未声明则算 `km/h` 与 `m/s`
  两种读法：结论相同就判（记 `unit_assumed`），相反就 `unit_ambiguous` 拒判并摊开两种读法；
  同一主体多个声明 → `unit_conflict`。
- `numeric/units.py` 建唯一系数表 `SPEED_TO_KMH`，`answer.py` 与 `check/core.py` 里散着的 `3.6` 全部改走它。
- 事实谓词 `SpeedUnit(主体, "m/s")`；`check_speed_kb(..., speed_unit="km/h")` 默认值是**接口约定**，
  自然语言层解析题面时若没写单位必须显式传 `None`。
- `policy.py` 登记 `unit_ambiguous` / `unit_conflict`，动作皆 `clarify`。
- `dialog.py` 增第三类槽位 `NEEDS_CALIBER`：能问、不代劳（单位是读法，不是可追加的值）。
- 题库 60 → 73：`boundary` 7 题（6 可判 / 1 不可判）、`caliber` 6 题（3 / 3）；快照 schema 3。

### 3 测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1622 passed / 0 failed**（1585 + 18 区间 + 19 口径） |
| 判定正确率 / 拒判正确率 | 1.0（57）/ 1.0（16） |
| 幻觉率 / 证据完整率 | 0.0（16）/ 1.0（57） |
| 澄清可回答 / 补全收敛 | 1.0（16）/ 1.0（6，`n_suppliable=6`） |
| 字面基线 | 0.5439 / 0.0 / 1.0 / 0.0（分母 57/16/16/57） |
| G2 / 冻结哈希 / 台账 | 未改动 |

### 4 踩的错

1. `_peak` 改成覆盖判定后，`kb.py` 里两处 `{label: (start, end)}` 还是元组，
   直接 `AttributeError: 'tuple' object has no attribute 'lo'`。教训同 N38：
   换掉一个内部数据结构，所有手工构造它的地方都要跟着换。
2. `speed_unit` 一开始默认 `None`，把所有既有 `check_speed_kb(text_speed=…)` 调用全变成
   「未声明单位」，一条测试都没过。想清楚才分开：**API 约定**（调用方传的数就是 km/h）
   与**数据缺失**（题面/库里没写单位）是两件事，默认值必须是 `"km/h"`。
3. 题面为 `速度 132 km/h`（无「记为」）时，放宽正则让结构层抢了 N4 的题；
   `test_does_not_grab_other_layers` 立刻红。收窄为 `速度(记为|为|是)`。
4. `boundary` 族第一版只有可判题，`test_every_family_has_both_answerable_and_unanswerable`
   拦下——这条规矩是对的，于是补了 `bnd-07`（右括号缺失）。

### 5 已知限制

- 单位只覆盖速度的 `km/h` / `m/s`；容量、间隔、长度都没有口径审计。
- 库内 `Occupancy/4` 无开闭字段，KB 路径一律按半开——这是约定，不是读出来的。
- 零长度窗（起=止）与跨日窗（23→1）语义仍未定。
- `speed_unit` 槽位只能问、不能自动补；不进补全收敛分母。
- `_peak` 变 O(n²)，当前规模无影响。

### 6 不能说的话

- 不能说「已支持区间开闭的完整语义」（库内窗仍半开，跨日/零长度未动）；
- 不能说「单位问题解决了」（只两种读法）；
- 不能说「系统能自动补单位」（只问，不代劳）；
- 不能说「不会再有单位幻觉」（声明本身可能是错的）；
- 不能说「幻觉率 0 说明没有口径幻觉」（题库自造，只覆盖想得到的误读）；
- 不能说「0.5439 是字面匹配的真实水平」（换题库就变）。


## N40 读法来源与反向误读（D-51 / D-52）

### 1 起因

两个探针，都是「同一个东西，两种来源，长一个样」：

1. 题面的 `[10,20)` 和库内 `Occupancy(…,10,20)` 读出来的 `bounds` 一字不差。
   但前者是原文写的，后者是我们按半开**约定**造的（`Occupancy/4` 没有开闭字段）。
   note 一律说「按题面括号计」——对库路径这句话是错的，那里根本没有题面括号。
2. 题面 `T2 占用 [20,10)`：`_intervals` 把 `hi < lo` 当空区间丢掉，剩一条窗，
   于是报「缺占用区间」并要求补第二条窗。用户明明给了两条。
   库路径 N37 已经分清（`INVERTED`），文本路径没跟上——**数据错被说成数据缺**。

### 2 做了什么

- D-51：读法来源四值 `text` / `kb` / `default` / `convention`。
  `SpeedCaliber.source`、`Interval.src` 各带一个；`proof` 新增 `bounds_source`，
  `speed_caliber` 新增 `source`。**不动 `bounds` 的形状**——既有 18 项区间测试钉的是
  `bounds` 的字符串，改它会逼着改一堆与本题无关的断言。
  结论句按来源换措辞：全 `text` 说「按题面括号计」，全 `convention` 说
  「库内窗无开闭字段，按半开约定计」，混合就两句都说。
- D-52：`_inverted(t)` 扫 `hi < lo`；容量与间隔在「少于两条窗」判断**之前**先报
  `inverted`，槽位 `occupancy_fix`（「改端点」而不是「补窗」）。坏窗不进算术：
  `proof` 里不给 `peak` / `slack`。
- `policy.py` 登记 `inverted` → `clarify`，放在 `unbound` 之后。
- 题库 73 → 78：新增 `inverted` 族 5 题（2 可判 / 3 不可判）；快照 schema 3 → 4。

### 3 测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1656 passed / 0 failed**（1622 + 21 provenance + 13 inverted） |
| 题库 | 78 题（59 可判 / 19 不可判），七族 |
| 六指标 | 1.0 / 1.0 / 0.0 / 1.0 / 1.0 / 1.0（分母 59/19/19/59/19/6） |
| 字面基线 | 0.5593（33/59）/ 0.0 / 1.0 / 0.0 |
| G2 / 冻结哈希 / 台账 | 未改动 |

### 4 踩的错

1. **CONFLICT 时多了一句「首尾相接不计交叠」**。`_bounds_tail` 对全半开固定返回这句话，
   但峰值已超容量时没有「宽松」要解释，这句话纯属误导（两条明明是重叠的）。
   加 `conflict=True` 分支，CONFLICT 下全半开不加尾部——恢复旧措辞。
2. 示例里取 `segs[0]['start']` 报 KeyError：`Segment.as_dict()` 的键是 `from` / `to`，
   不是 `start` / `end`。改成直接打印整个 segments。
3. 库路径 capacity 的 `bounds_source` 键是 `T1#1`（段标签带序号），不是 `T1`。
   测试一开始写死 `{"T1": ...}` 直接红——这提醒「证据里的键是段标签，不是车名」。
4. 题面写了 `m/s` 时，结论句还留着「**库内** 30 m/s 换算而来」。来源都记了 `text` 却
   还说「库内」，等于新字段没被用上。按 `source` 换「题面 / 库内」。
5. `hasSectionCapacity` 写成 `SectionCapacity`，容量解析不到，测试在 KeyError 上才暴露。

### 5 已知限制

- 来源只标两处（速度单位、区间开闭）；容量、间隔、长度的口径都没有来源字段。
- `convention` 是**记账**：库内 `Occupancy/4` 仍无开闭字段，半开仍是我们的约定。
- `inverted` 只在新文本路径报；库路径仍由 `read_windows` 报，两套实现未合并。
- 零长度窗、跨日窗仍在灰区（`[0,0]` 说了「是一个时刻」，`[0,0)` 说了「空」，但语义未定）。
- `source` 不校验读法本身对错：库声明 `m/s` 若本身写错，照样按错的算。

### 6 不能说的话

- 不能说「读法来源已可追溯」（只有两处，不是全系统）；
- 不能说「库内窗现在能读开闭了」（仍约定半开）；
- 不能说「窗写反已被全面拦住」（只拦文本路径的 `hi < lo`）；
- 不能说「数据错和缺数据已经完全分清」（零长度、跨日仍在灰区）；
- 不能说「来源标签让结论更准」（结论数字一个没变，只是证据更可复核）；
- 不能说「`convention` 是标准规定」（它是本项目对无字段结构的读法约定）。


## N41 外部调用接口（D-53）

### 1 起因

P4 的第一步。要验一条约束，外部只能 `from tfm.llm.contract import ask_json`——
这要求对方有包、有 PYTHONPATH、会写 Python。而 function calling 的真实形态是
「模型产出一段 JSON，宿主执行，拿回一段 JSON」，中间不允许 Python 语义泄漏。

缺的不是推理，是**一层边界**。

### 2 做了什么

- `tfm.serve`：`request.py`（解析 + 9 个错误码）、`handler.py`（`handle` 永不抛异常）、
  `cli.py`（`python -m tfm.serve --in/--out`，JSONL 逐行）。
- 请求：`id` / `question` / `facts` / `as_of` / `agent`。`facts` 不写 `fact` 前缀，
  内部补上再交给 `parse`。
- 响应：`{"id", "ok", "response"}` 或 `{"id", "ok", "error": {code, message, index?}}`。
  `response` **就是** `ask_json` 的输出，不另造一套。
- 退出码：全 ok → 0；有错 → 1；文件/参数错 → 2。
- 不加题库、不动快照、不改指标——这是接口层，不是能力层。

### 3 测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1691 passed / 0 failed**（1656 + 35） |
| 示例 | 18 个，新增 `18_serve` |
| 冒烟（5 行，含坏 JSON 与缺字段） | ok=3 error=2，输出 5 行，`id` 全部对齐 |
| 题库 / 六指标 / 快照 | 未改动 |

### 4 踩的错

1. **`id` 在坏请求上丢了**。`handle` 先用 `obj.get("id")` 取，但 CLI 传进来的是**原始字符串**，
   `isinstance(obj, dict)` 为假，于是 `id=None`。补齐 `_peek_id`：字符串先 `json.loads`
   再取 `id`；但只要 JSON 本身坏了，就只能回 `null`——这一条写进 API 文档。
2. `"这不是事实"` 竟然通过了 `parse`（中文谓词名合法），`bad_fact` 没触发。
   换 `"Occupancy(T1, Section_BC"`（缺右括号）才真的报错。**测错误路径必须用真会坏的输入**。
3. 空库问「容量为 1 是否超容量」得到的是 `NOT_APPLICABLE`，不是 `None`。
   断言 `!= "CONFLICT"` 才对——`None` 是「没答」，`NOT_APPLICABLE` 是「答了：不知道」。

### 5 已知限制

- 每行独立建库，无缓存；千条级够用，万条会慢。
- 无并发、无鉴权、无端口。
- `bad_json` 行无法回填 `id`（那一行不可解析）。
- `facts` 只接静态事实，不支持规则/派生。

### 6 不能说的话

- 不能说「已经接入了大模型」——模型侧还是空的；
- 不能说「性能满足生产」——没压测、没并发；
- 不能说「接口稳定」——包装层第一版；
- 不能说「有了接口指标就更高」——指标与接口无关。

---

## N42 - 工具输出的转述保真度（D-54）

> 日期：2026-12-19 ｜ 题库 78 题未动 ｜ 测试 1691 → 1727 ｜ 指标单列，**不并入六指标**

### 1 问题

N41 把系统包成了一个 `tfm_check` 工具。工具答对，不代表用户听到的就是对的：
`NOT_APPLICABLE`（本次判不了）在中文里长得太像「没问题」。
于是造两个桩，**发同一个调用、拿同一份返回**，只让它们用不同方式转述：

| 桩 | 转述策略 |
|---|---|
| `careful` | `clarify` 就说「信息不足，需要补 X」；`REFUTED`/`CONFLICT` 说不满足；`ENTAILED` 说满足；其余明说「本次未判定」 |
| `careless` | 只看有没有判出违规，否则一律「满足」 |

### 2 指标

- 转述保真率 = 说法与结论同向的题数 / 78
- 未判定当通过 = 结论不是三个判定值，却被说成「满足/符合」
- 反向错报 = 该说满足的说成不满足，或反之

「同向」靠固定词表判方向，顺序固定 **未判定 → 否定 → 肯定**，
并对 `未超过/不超过/未达到` 这类「否定的肯定词」先做替换——否则好桩会被自己的合格句判成说反。

### 3 测试结果

| 桩 | 题数 | 保真率 | 未判定当通过 | 方向说反 |
|---|---|---|---|---|
| careful | 78 | **1.0000** | 0 | 0 |
| careless | 78 | **0.7564**（59/78） | **19** | 0 |

`careless` 失真的 19 题**恰好就是 19 道不可判题**：坏桩对 59 道可判题说得都对，
毛病全在「不知道的时候硬给结论」。分族保真率最低是 `caliber` 0.5000、`inverted` 0.4000。

| 项 | 结果 |
|---|---|
| 全量测试 | **1727 passed / 0 failed**（1691 + 36） |
| 示例 | 19 个，新增 `19_pilot` |
| 题库 / 六指标 / 快照 | 未改动 |

### 4 踩的错

1. **「未超过」把好桩判成了说反**。首轮 careful 只有 0.71——容量合格句「同时占用峰值 2 未超过容量 3」
   含否定词 `超过`。加 `NEGATED_PASS` 表先替换成「符合」才修好。**这条如果不修，指标会把合格的转述算成失真。**
2. 桩的说法原来取 `answer` 的第一句，拿到的是「检查：资源容量」这种表头。改用 `check.note` 才是结论句。
3. `pytest.fixture` 写成类内实例方法会触发 `PytestRemovedIn10Warning`（实例属性对方法不可见），改成模块级 fixture。

### 5 已知限制

- 桩不是模型：不会误读问句、不会自编事实，失真只来自转述策略。
- 词表判定粗，同义改写会漏判，指标可能偏乐观或偏悲观。
- 只测单轮，不测「模型自己补事实再调」。
- 不测延迟、token、成本。
- `careless` 是人为构造的最坏策略，不代表任何真实模型行为。

### 6 不能说的话

- 不能说「接入了大模型」——两个都是桩；
- 不能说「careful 证明了系统可靠」——它只证明转述规则写对了；
- 不能说「保真率 1.0 说明不会幻觉」——字符串规则只覆盖几个词；
- 不能说「careless 就是真实模型的样子」——人为构造的下界；
- 不能说「这项指标能替代人工评估」——只查方向，不查论证质量。

---

## N43 - 补充值先过受理门槛（D-55）

> 日期：2026-12-19 ｜ 题库 78 题未动 ｜ 测试 1727 → 1762 ｜ 改动集中在 `tfm.llm.dialog`

### 1 问题

N38 把「判不出来就问一句」做通了，N41/N42 把结论包成工具并盯住转述。
中间还漏了一环：**用户补回来的那句话，本层是照字面拼进题面的**。

探针 A：`converse("BC 区段容量上限若干，是否超容量？", {"capacity": "2026 年大概是 1 列"})`
→ 注入「BC 区段容量为 2026」，2026 是合法正整数，检查层照收 → `ENTAILED`（够用）。
真意是 1 列、库内占用 2 列 → 应当 `CONFLICT`（超容量）。**结论方向被带反。**

探针 B：补 `0` / `-1` / `0.5`，注入成功、`turns` 记了「已补」，但下一轮仍是同一个
`clarify` 且说「题面未给容量值」。用户视角是「我明明说了」。

顺便更正 `HANDOFF.md` §7 的一条旧记录：那里写「补 −3 会被当容量算出 `ENTAILED`」，
实测不成立（负数被检查层丢弃，回到澄清）。真正会算出 `ENTAILED` 的是探针 A 的年份。

### 2 决策

- 抽数先剔噪声：`\d{4}\s*年`、`第\s*\d+\s*[号期版]`、`\d+\s*号(线|方案|文件)`；
- 按槽位校域：capacity 正整数 ≥1、min_gap ≥0、speed_limit >0；
- 拒收抛 `SupplyRejected(ValueError)`，理由闭集 `no_number / no_text / not_integer / below_min`；
- 拒收**不注入**、`self.question` 不变、`turns` 追加一条 `reject`、可重答同一格。

### 3 测试结果

| 补的话 | 修复前 | 修复后 |
|---|---|---|
| `2026 年大概是 1 列` | 容量 2026 → `ENTAILED` | 容量 1 → `CONFLICT` |
| `第 3 号方案里是 1 列` | 容量 3 → `ENTAILED` | 容量 1 → `CONFLICT` |
| `3 号线说是 1 列` | 容量 3 → `ENTAILED` | 容量 1 → `CONFLICT` |

| 项 | 结果 |
|---|---|
| 全量测试 | **1762 passed / 0 failed**（1727 + 35） |
| 示例 | 20 个，新增 `20_supply_guard` |
| 题库 / 六指标 / 快照 | 未改动 |

### 4 踩的错

1. 拒收记录插进 `turns` 后，`supply` 里「上一轮必须是 clarify」的判断会把重答挡住。
   改成往回找最近一条带 `clarify` 的记录，`slots` 同理。
2. `_sentence` 原来对 `capacity` 允许小数（`"12.5"` 直接拼进去），检查层又不认，
   于是又是一次「补了等于没补」。域校验顺带把它堵住。
3. 一度把 `min_gap` 的下界写成 `>0`：**0 是合法的**（不允许同时占用），差点把合法值判成非法。

### 5 已知限制

- 中文数字不认（「两列」→ `no_number`），理由对了，但没解决；
- 无上限：容量补 1e9 也受理；
- `topology` / `section` 不查区段名是否真在库里；
- 噪声表是列举不是解析；
- 补进来的值只在 `turns` 可追，`proof` 里看不出「这个容量是补的」；
- 拒收后 `converse` 直接停，不替你重问。

### 6 不能说的话

- 不能说「补充值已经校验过了」——只校类型与下限，不校与事实库是否矛盾；
- 不能说「抽数已经可靠」——噪声表是列举；
- 不能说「中文数字支持了」；
- 不能说「多轮收敛率提升」——题库与口径都没动，六指标一个数没变。

---

## N44 - 窗的形态（D-56）

> 日期：2026-12-19 ｜ 题库 78 题未动 ｜ 测试 1762 → 1803 ｜ **判定一个都没改**

### 1 问题

N40 修掉了「写反被说成缺窗」（`hi<lo` 那条）。同一类错误还有两张脸：

| T1 的窗 | 改前的结论 | 毛病 |
|---|---|---|
| `[0,0]` | `CONFLICT`，峰值 2 | 把 `[0,0]` 读成「一个时刻」，**一个字没说** |
| `[0,0)` | `unbound` + `occupancy` | 说「缺占用区间」，让用户去补一条；可那条空窗补完还在 |
| `[23,1)` | `inverted`：「先确认端点」 | 跨零点也长这样，系统只给了一种解释 |
| `[20,10)` | 同上 | 确实更像写反，但系统分不清，也不承认分不清 |

### 2 决策

`regime_of(iv)` 给四种形态：`normal` / `point`（起止相同且双闭）/ `empty`（起止相同、至少一端开）/ `inverted`（止小于起）。

- 空窗丢弃后仍有 ≥2 条窗 → 照常判，`proof["empty_windows"]` 记名字；
- 丢弃后 <2 条且有空窗 → 报 `empty_window` + 槽位 `occupancy_fix`（改端点或删掉），
  **不是** `occupancy`（补一条）；
- 有 `point` 窗 → `proof["point_windows"]` 记名字，结论句不动；
- `inverted` 说法改成「可能是写反了，也可能是跨零点；本层不按跨日算」，码与动作不变；
- 两个新键**只在有对应窗时出现**，正常题 `proof` 一个键都不多。

### 3 测试结果

| 项 | 结果 |
|---|---|
| 全量测试 | **1803 passed / 0 failed**（1762 + 27 + 13 + 1） |
| 新增测试 | `tests/test_window_regime.py` 27 项、`tests/test_window_fix.py` 13 项 |
| 改动既有测试 | 5 处（`unbound`→`empty_window`、旧措辞→两种可能、政策码清单加一个、`occupancy_fix`→`window_fix` 两处） |
| 自检补丁 | 空窗/写反窗槽位改 `window_fix`（可补）、`_windows` 同名后者覆盖、`_inverted` 改用 `_windows` |
| 示例 | 21 个，新增 `21_window_regime` |
| 78 题 | `verdict`/`action` 变化 **0** 处；`proof_keys` 只 `inv-05` 多 `point_windows` |
| 快照 | 重生成（仅上述一处差异） |

### 4 踩的错

1. 先在 `_intervals` 里过滤，再想「空窗」就没法区分「窗写了但是空」与「压根没写」。必须让 `_windows` 保留被丢弃的窗。
2. 一度想把 `23→1` 判成「跨日」并按 24 小时折返算——**立刻否掉**：那等于替用户编一个语义，且 `[30,10)` 也会被折返。所以只改说法，不改算术。
3. 空窗的槽位一开始写成 `occupancy`（沿用旧分支），等于让用户再补一条正常窗，那条空窗还在——旧的毛病原样复发。

### 5 已知限制

- `inverted` 仍分不开写反与跨零点，两个码、动作、槽位完全一样；
- `point` 窗算一个时刻、占一列车：这个语义**没被证明是用户意图**，只是记录下来了；
- 库路径未覆盖（`read_windows` 只看数值），`Occupancy(T1,23,1)` 仍按反序；
- 空窗只在文本路径被认出；
- 一天 24 小时不是硬约束，`[30,10)` 也会被说成「可能跨零点」。

### 6 不能说的话

- 不能说「跨日窗支持了」——只改措辞，算术仍拒判；
- 不能说「空窗问题解决了」——只是不再说成缺窗，用户仍要自己改；
- 不能说「时刻窗语义定了」——只是写进证据，没定；
- 不能说「写反和跨日能分开了」——分不开，只是承认分不开；
- 不能说「库路径也修了」——只修了文本路径。

---

## N44 自检与补丁 - 把「改库」换成「改这句话」（D-57）

> 日期：2026-12-19 ｜ 题库 78 题未动 ｜ 测试 1789 → 1803 ｜ 六指标一个没变

N44 交付后按要求做了一次自检，不是重跑测试，而是按四条线找「说不通的地方」：
死代码、语义冲突、重复计算、**用户指引**。最后一条查的不是代码错，是话说不说得通。

| # | 问题 | 性质 | 处置 |
|---|---|---|---|
| 1 | `_intervals` 在 `src/` 里零调用者 | 死代码 | 删 |
| 2 | `Interval.empty` 把 `hi<lo` 也叫 empty，`regime_of` 却叫 `inverted` | 语义冲突（N40 bug 的温床） | 改成 `regime_of(self)=="empty"` |
| 3 | capacity/gap 各扫一遍正则取点窗 | 重复计算 | 复用已算好的 `win` |
| 4 | 空窗/写反窗报 `occupancy_fix`，而该槽位不可补——系统答「需要改事实库」，可本题没有库 | **错误指引** | 改 `window_fix`（可补，D-57） |
| 5 | 文档计数 1788 / 26 项 / 4 处与实际不符 | 记录失真 | 校为 1803 / 27+13 / 5 处 |

第 2 条为什么重要：`Interval(20,10).empty` 为真同时 `regime_of` 说 `inverted`，两个名字指同一件事却互相矛盾。
N40 那个 bug 正是「写反的窗被当空窗丢掉」，于是把数据错说成数据缺；只要再有人写一句 `if iv.empty: continue`，bug 就原样回来。

第 4 条是这次真正有价值的发现。设计时只想着「窗写错了要改，改窗就是改数据」，
漏了一层：**改哪个数据取决于窗是从文本来的还是从库来的**。纯文本题里，用户重说一句就完了，
系统却让他去动一个并不存在的事实库。改法：

- 空窗、写反窗槽位 `occupancy_fix` → `window_fix`，进 `SUPPLIABLE`；`occupancy_fix` 留给真正的库改动；
- `_sentence` 对 `window_fix`：答案没写「占用」就补上目标车名；不含 `[起,止)` 形状按 `no_text` 拒收；
- `_windows` 同名**后者覆盖前者**——补全注入句追加在题面之后，只有「后写的算数」才能盖掉旧窗；
- `_inverted` 改为只看最终生效的窗，否则旧的反序窗一直挡着，补完仍判 `inverted`。

实测（`examples/22_window_fix.py`）：空窗补 `[0,5)` → `CONFLICT` 且 `empty_window` 消失；写反补 `[10,20)` → `ENTAILED`；
答「就按原样吧」→ 拒收 `no_text` 且可接着再答。

顺带查清一件事：**带库时这个分支根本不触发**。同一问句带 `_facts(TWO)` 得到 `explain / CONFLICT`，
走 `check_capacity_kb`，题面的窗完全不参与——`empty_window` 只在无库的纯文本路径生效。

**不能说的话**：不是「空窗问题解决了」（只是从改库变成重说一句）；不是「窗的语义定清了」；
不是「系统能自动修窗」；不是「库路径也修了」；不是「槽位改名无影响」（按旧槽位写分支的调用方会静默失效）。

---

## N45（D-58）题面的窗 vs 库里的窗

> 日期：2026-12-19 ｜ 题库 78 题未动 ｜ 测试 1803 → 1825 ｜ **判定一个都没改**

### 一句话

同一句话，**有没有库，结论可以相反**；本单元把「谁算数」定成题面，并且必须把库里的不同说法念出来。

### 探针（先测，再改）

| 题面 | 库 | 改前 | 改后 |
|---|---|---|---|
| `T1 [0,5)，T2 [5,10)，容量 1` | T1 10–20、T2 12–16 | `CONFLICT`（峰值 2） | `ENTAILED`（峰值 1）+ `kb_disagrees` |
| 同上 | 无库 | `ENTAILED` | `ENTAILED` |
| `T1 [10,20)，T2 [12,16)` | T1 10–20、T2 12–16 | `ENTAILED` | `ENTAILED`，不出码 |

改前有库与无库结论相反，且**一个字都不提**「你写的窗我没用」。

### D-58：题面写了窗就以题面为准

理由三条：① 答的必须是用户问的那组数据；② 题面窗带开闭，库窗没有，题面信息更全；
③ 用户是最近发言方（N43 的受理门槛已经保证题面的数不是乱写的）。

题面**没**写窗时，N14 的「库为准」不变——查库本来就是这时才该干的事。

### 影响面

78 题里走库 33 道，其中题面也写窗的 **0 道**——所以题库判定零变化。
这不是因为改动无害，而是因为题库的分工就是「题面不写窗 → 才查库」。

### 实现

- `kb._segments_from_question(windows, section)`：题面窗转 `Segment`，标签 `T1#1`；
- `check_capacity_kb` / `check_gap_kb` 增 `windows`，`proof["occupancy_source"]="question"|"kb"`；
- 方向感知 + 题面窗 → 拒判（题面窗没有方向归属）；`as_of` + 题面窗 → `unsupported_mix`；
- `answer._question_windows` / `_has_broken_window` / `_annotate_kb_disagreement`：
  坏窗时不拿库遮过去；按 `(车名,起,止)` 三元组比差异，不同则念出库里的窗；
- `policy`：`kb_disagrees → explain`、`unsupported_mix → refuse`；`contract.caveats_of` 两条派生。

### 踩的坑（已修 + 回归）

`replace(..., 1)` 的锚点 `if agent is not None or (as_of is not None and windows is None):`
在 capacity 与 gap 两个函数里都有，命中了前面那个——`check_capacity_kb` 返回 `kind="gap"`。
判定和码都对，测试全绿，是跑示例看到「本次不作答（gap）」才发现的。
加 `TestKindIsNotLeaked` 两条钉死。

### 实测

`examples/23_question_windows.py` 八块；`tests/test_n45_question_windows.py` 21 项；
快照重生成 verdict/action **0 变化**，26 题 `proof_keys` 多 `occupancy_source`；
六指标全不变（判定 1.0 / 拒判 1.0 / 幻觉 0.0 / 证据 1.0 / 澄清 1.0 / 收敛 1.0）。

### 不能说的话

不是「库不再覆盖题面」（只在容量/间隔 + 题面有窗一条路上成立）；不是「用户写错会被纠正」
（只念出库里的写法，不判谁对）；不是「开闭差异也会提示」（比写法只看车名与起止）；
不是「多车场景已支持」（题面有窗时库里其他车不参与）；不是「两路余量一致了」。

---

## N46（D-59）一条窗的容量题，问得出、答得上

> 日期：2026-12-19 ｜ 题库 78 题未动 ｜ 测试 1825 → 1863 ｜ **判定一个都没改**

### 一句话

上一单元的结论是「题面窗算数」；这一单元问的是同一个问题的反面：
**当只有一条窗时，系统说的话用户能不能照着答**。实测答案是不能。

### 探针（先测，再改）

| # | 题面 | 改前 | 改后 |
|---|---|---|---|
| A | `B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？` | 问「C 至少两条占用窗」 | 问「除 T1 之外，B—C 区段上还有别的列车占用吗？」 |
| B | 题库 `cap-22` | 问「Section_BC 至少两条…」 | 问「除 T1 之外，BC 区段…」 |
| C | `…本区段只有这一列车，是否超容量？` | **与 A 逐字相同**（这句话没被听见） | `ENTAILED` + `partial_occupancy` + 边界 caveat |
| D | `T1 在 B—C 区段占用多少？` | `clarify` 且 `clarify=[]` | `clarify` + `window_fix` 槽位（问一条窗） |

三处毛病：区段被截成一个字母（`B—C` → `C`）、内部名 `Section_BC` 直接进问句、
把「造一条数据」的责任推给用户，而用户明明已经把答案说了。

### D-59：拒判可以，但问句必须答得出

六条规则（详见 `docs/N46_DESIGN.md` §3）：问句用人话、单窗先问有没有别的车、
「没有」是合法答案、答「有」就接着要那一列车的窗、零窗只要一条、
说了澄清就不许给空列表。

### 为什么不自动判「够用」

单窗 + 容量 1，数学上就是「不超」。**不做**——系统只看到一条窗，
不知道这一段还有没有别的车；直接答「够用」等于拿一条数据担保全体。
所以只有两种诚实做法：问一句，或拒判。本单元选「问一句」，因为用户一句话就能答。

「没有别的车」是**用户声明**，`proof.sole_train_source` 记 `"user"`，
并在 caveat 里写明「系统无法核实未登记的列车」。

### 实现

- `core._slot(..., label=)`、`_sec_label` / `_first_train` / `_sole_train` / `_window_ask`；
- `_check_capacity` / `_check_gap`：窗数 0 / 1 / 坏窗三路分开；单窗 + 声明 → 判 + `partial_occupancy`；
- `kb._precheck(..., sole_train=)`、`_human()`：库路径同规则，问句去掉 `Section_`；
- `dialog`：`SUPPLIABLE` 加 `other_trains`；是否词表（否定优先，「不确定」一律拒收）；
  `SUPPLY_REJECTS` 加 `need_window` / `no_yes_no`；
- `Answer.slots` 新字段（`detail` 仍只覆盖 `route=check`）；`clarify_of` 先读 slots 再读 detail；
- `policy`：`partial_occupancy → explain`；`contract.caveats_of` 派生一条边界说明；
- 快照 `SNAPSHOT_SCHEMA` 4 → 5（rows 加 `slots`）。

### 实测

`examples/24_single_window.py` 八块；`tests/test_n46_single_window.py` 37 项；
`tests/test_dialog.py` 一条旧断言按新语义改写并新增一条（库路径单窗收敛）。
`TOTAL=1863 FAIL=0 ERR=0 TIME=13.15s`，`check_all.ps1` exit 0，24 个示例全 `[OK]`。
快照重生成：**verdict/action 0 变化**，六指标全 1.0。

### 不能说的话

不是「单窗问题解决了」（靠用户确认）；不是「只有一列车时结论可靠」（只对那一条窗）；
不是「问句质量有客观标准」（机检只查有没有泄露标识符）；不是「系统能自动补全」
（只会问不会补）；不是「`clarify=[]` 已全面消除」（只在能抽到车名/区段时兜底）。

---

## N47（D-60）题面说了几列车，证据是不对称的

> 日期：2026-12-19 ｜ 题库 78 题未动（0 变化） ｜ 测试 1863 → 1896

### 一句话

上两单元在修「缺数据时怎么问」；这一单元修的是**缺数据时不能答什么**。

### 最硬的一条：P12 答错了方向

```
B—C 区段最小间隔 3，本区段共 3 列车，T1 占用 [0,5)，T2 占用 [10,12)，是否满足？
→ 改前：ENTAILED（比较 1 对，余量 2）
```

题面说 3 列车，只给了 2 条窗，第 3 条插在 5–10 之间就破了。系统答「满足」——
把「没看见」当成了「不存在」。

反方向却是对的：同样缺 1 条窗，但已见的两条已经重叠超容量，答 `CONFLICT` 没问题——
再补列车只会更糟。**这就是不对称：证伪可以只用一部分，证成必须看全。**

### 决策 D-60

| 规则 | 内容 |
|---|---|
| R1 | 「共 3 列车」「共三列车」「3 趟车」→ `known_trains=3`，进 proof |
| R2 | 已见冲突即判，码加 `partial_witness`，caveat 说明「只用到了已见的那几条」 |
| R3 | 要答「满足」必须 `seen >= known`，否则要窗：「还缺 N−k 条」 |
| R4 | 零窗 + 已知数列 → 要一条，说清已知几列（旧版槽位是空的） |
| R5 | 多轮受理三种回答：没有 / 数字 / 一条窗 |
| R6 | 中文数字只做 1–10，只用在列车数上 |

### 一个自相矛盾被修掉

`need_window` 的提示原文是「还有别的车就把那条窗写出来，**例如「T2 占用 [5,10)」**」，
而受理器只认 yes/no——用户照着提示写，被自己的提示拒收。现在这一格收三种回答。

### 实测

`examples/25_train_count.py` 八块；`tests/test_n47_train_count.py` 33 项。
`TOTAL=1896 FAIL=0 ERR=0 TIME=13.54s`，exit 0，25 个示例全 `[OK]`。
快照重生成并逐行比对：**78 行 verdict/action 0 差异**，schema 仍为 5。
六指标不变（题库题面不写列车数）。

### 不能说的话

不是「窗数不全的问题解决了」（只在题面明说列车数时成立）；
不是「系统知道有几列车」（只知道用户说有几列车）；
不是「结论更准了」（只堵住「缺窗也答满足」这一个口子）；
不是「提示与受理不矛盾了」（只补了 `other_trains` 一格）；
不是「中文数字支持了」（只有 1–10，只在列车数上）。


## N48（D-61）同一列车的第二条窗，是第二段

> 日期：2026-12-19 ｜ 题库 78 题未动（0 变化） ｜ 测试 1896 → 1927

### 一句话

前三单元在修「缺数据时怎么问」，这一单元修的是**已有的数据被悄悄丢掉**。

### 硬证据：同一道题，写不写第二段，结论相反

```
B—C 区段容量为 1，T1 占用 [0,5)，T2 占用 [3,8)，T1 占用 [10,15)，是否超容量？
→ 改前：ENTAILED（峰值 1）
→ 改后：CONFLICT（峰值 2，T1 第 1 段与 T2 在 [3,5) 上重叠）
```

原因很具体：`_windows` 用 `dict[车名]` 收窗，同车再写一条就把前一条冲掉，
注释理由是「多轮补全注入句追加在题面之后，应当算改过了」。文本路径一直没跟着改，
而库路径早在 N17 就修过同一件事（「同车多段各算一段」）。

### 决策 D-61

| 规则 | 内容 |
|---|---|
| R1 | 同车多段保留并编号 `T1#1`/`T1#2`；只有一段的车仍是 `T1`（既有输出一个字符不变） |
| R2 | 容量按段计：同车两段重叠算峰值 2，暴露数据异常而不是抹平 |
| R3 | 间隔不比同车对（对齐 D-25）；`compared` 只计跨车对 |
| R4 | 证据留段名，正文说人话（`T1 第 2 段`；只有一段的车不编号） |
| R5 | 「改」在多轮层：`supply` 原地替换同车最后一条，写 caveat 说明改掉了哪条 |
| R6 | 一次多条本来就能受理，问法里补一句「也可以一次给多条」 |
| R7 | `converse` 一格可给 list，逐条补 |

### 为什么不把「改还是加」放进检查层

检查层只看见一段文本。要猜「这句是改还是加」，得知道这句话在对话里是什么位置——
那是 dialog 的事。硬猜的后果就是原来那个 `dict` 覆盖：一个沉默的猜测，
把两种意图都做坏了。

### 实测

`examples/26_segments.py` 九块；`tests/test_n48_segments.py` 30 项；
`tests/test_window_fix.py` 里 N44 的「同名后者覆盖」按新语义改写为 `TestWindowsBySegment`。
`TOTAL=1927 FAIL=0 ERR=0 TIME=13.5s`，exit 0，26 个示例全 `[OK]`。
快照重生成并逐行比对：**78 行 0 差异**（verdict 与 proof 全同），schema 仍为 5。

### 不能说的话

不是「同车多段分析完成了」（只做到按段计数与不计同车间隔，没有折返/交路语义）；
不是「写两条同车窗一定是两段」（多轮里那条是改写）；
不是「数据异常会被报出来」（同车两段重叠只算峰值 2，不单独提示）；
不是「一次能补无限多条」（`converse` 仍按轮次走，`supply` 一次一句）；
不是「结论因此更准了」（只修了「被静默吞掉一条窗」这一种错）。


## N49（D-62）峰值必须能被证据解释——零长度接触

> 日期：2026-12-19 ｜ 题库 78 题（1 行快照变化，verdict 0 变化） ｜ 测试 1927 → 1944

### 一句话

前三单元修「缺的数据怎么问」，N48 修「已给的数据被吞掉」，这一单元修**给出的证据互相打脸**。

### 硬证据：一句话里自己反驳自己

```
B—C 区段容量为 1，T1 占用 [0,5]，T2 占用 [5,10]，是否超容量？
检查：资源容量。结论：同时占用超过容量，容量约束被违反。
同时占用峰值 2，容量 1；交叠：无交叠
余量 -1 列（超员 1 列）
```

结论说超员、证据说没有交叠。根子在两条判据各管一半：

| 函数 | 判据 | `[0,5]` 与 `[5,10]` |
|---|---|---|
| `_overlaps` | 长度 `hi - lo > EPS` | 不算交叠 |
| `_peak` | 逐点 `covers(t)` | 5 这一刻两条都覆盖 → 峰值 2 |

`_peak` 是 N39（D-49）改成「按覆盖采样」的，`_overlaps` 没跟着改——注释里那句
「首尾相接不算」在只关心「重叠了多久」时是对的，但结论已经不只问时长了。

题目库里就有这道题（`bnd-01`），一直答对结论、说错证据。

### 决策 D-62

| 规则 | 内容 |
|---|---|
| R1 | 新增 `_touches(iv)`：交集长度 ≈0 且该点被两条 `covers` → `(a, b, p)` |
| R2 | `proof["touches"]` 非空才写（正常题证据一个字不多） |
| R3 | 正文分两截：`有长度的交叠：…；单点重合：T1、T2 在 5 这一刻` |
| R4 | 判定不动，`pairs` 语义不动 |
| R5 | 库路径同键名同构（库窗半开，通常为空） |
| R6 | 峰值 ≥2 而两者都空 → 自报「内部不一致，请报告」；正文按时刻聚合，三条同点只说一句 |

### 为什么不改 `_overlaps`

`pairs` 回答「重叠了多久」，`touches` 回答「在哪儿撞上了」。把零长度塞进 `pairs` 会让
区间列表里出现 `[5,5)` 这种看起来空的东西，间隔与渲染都跟着受累。两个问题，两个字段。

### 实测

`examples/27_touch.py` 八块；`tests/test_n49_touch.py` 17 项。
`TOTAL=1944 FAIL=0 ERR=0 TIME=16.45s`，exit 0，27 个示例全 `[OK]`。
快照重生成：**78 行里 1 行变化**（`bnd-01`，仅 `proof_keys` 多 `touches`），**verdict 零变化**，
六指标一致，schema 仍 5。

### 不能说的话

不是「容量分析已完整」（只补了零长度接触这一种缺口）；
不是「峰值口径统一了」（两套判据仍在，`touches` 只是桥）；
不是「三条以上同点重合也报清楚了」（`proof` 里仍是两两组合，只有正文聚合）；
不是「闭区间问题解决了」（库窗按半开读，本问题只存在于题面写 `]` 时）。

## N50（D-63）同一列车不能同时占两段——数据矛盾只挡证成

> 日期：2026-12-19 ｜ 题库 78 题（0 行快照变化） ｜ 测试 1944 → 1976

### 一句话

N48 让同车多段「各算一段」，这是对的；但**按段计数被直接拿去判容量**，于是 1 列车被算成
2 列车，结论从「够用」翻成「超员」。这一单元把两个计数分开，判定改用「几列车」。

### 硬证据：一句话里自己打自己

```
B—C 区段容量为 1，T1 占用 [0,10]，T1 占用 [3,8]，是否超容量？
检查：资源容量。结论：同时占用超过容量，容量约束被违反。
同时占用峰值 2，容量 1；交叠：T1 第 1 段∩T1 第 2 段=[3,8)
余量 -1 列（超员 1 列）
```

正文写着「T1 第 1 段与 T1 第 2 段相撞」，结论却说「超员 1 列」。实际只来了 1 列车，
没超容量——这份数据本身不成立。把数据错误说成运力不足，会让人去加车。

| 探针 | 题面 | 改前 | 改后 |
|---|---|---|---|
| P1 | 同车两段重叠 | `CONFLICT`、峰值 2 | `NOT_APPLICABLE` + `same_train_overlap` |
| P2 | 同车两段不重叠 | `ENTAILED` | `ENTAILED`（不变） |
| P3 | 同车重叠 + 他车不相交 | `CONFLICT` | `NOT_APPLICABLE` |
| P4 | 点窗落在自己另一段里 | `CONFLICT` | `NOT_APPLICABLE`（「5 这一刻重合」） |
| P5 | 同车重叠 + 跨车真超 | `CONFLICT` | `CONFLICT`，多一条说明 |

### 决策 D-63

| 规则 | 内容 |
|---|---|
| R1 | `_train_peak(iv)`：按 base 名去重，同一列车多段只占一个位置 |
| R2 | `_same_train_overlaps(iv)`：同 base 两段重叠或单点接触 → `(a, b, lo, hi)` |
| R3 | 判定改用 `peak_trains`；`> capacity` 仍 `CONFLICT`，若同时有同车重叠则加码 |
| R4 | `peak_trains <= capacity` 且有同车重叠 → `NOT_APPLICABLE`，不说超容量，槽位 `window_fix` |
| R5 | `proof["peak"]` 仍按段（兼容），`peak_trains` 仅在两者不同时写；`slack` 改按列车算 |
| R6 | 库路径同构（含方向感知分支） |

与 D-60 同构：**证伪可只用部分证据，证成必须证据自洽**。跨车已经超了，那你补数据只会更糟，
结论可靠；跨车没超、只因为自己重叠才显得超，那就不能下结论。

### 一个设计时没想到的改动

渲染必须把同车对从「交叠」一栏**剔出去**。P5 的 `pairs` 有三条，其中 `T1#1∩T1#2` 混在
「交叠」里，读者会数成三处相撞。现在：跨车对进「交叠」，同车重叠另起一行
「同一列车重复占用：…（按段算 3 段，按列车算 2 列）——数据自相矛盾」。

### 实测

`examples/28_same_train.py` 八块；`tests/test_n50_same_train.py` 32 项。
`TOTAL=1976 FAIL=0 ERR=0`，exit 0，28 个示例全 `[OK]`。
快照重生成：**78 行 0 变化**（题库无同车重名窗），六指标一致，schema 仍 5。

三个旧钉子被本单元推翻并改写：`test_multi_segment.py::..._peak_is_two`（改名并改断言）、
`test_n48_segments.py::...overlapping_counts_twice`（保留按段 2、去掉 `CONFLICT` 要求）、
`test_explain.py` 差额集合（加 `same_train_overlap`）。

### 不能说的话

不是「同车重叠已经能自动识别」（只在容量路径、同 base 名的段之间）；
不是「数据质量检查已具备」（只查了这一种矛盾）；
不是「峰值口径统一了」（按段 2 与按列车 1 两个数并存）；
不是「同车重叠的题现在结论更准了」（是把「说错方向」换成「不下结论」）；
不是「两列车同名也能发现」（同名会被当成一列车的两段）；
不是「间隔检查也跟着修了」（没修）。

## N51（D-64）间隔要按「全部跨车对」比——同车段不能再把跨车对挤掉

> 日期：2026-12-19 ｜ 题库 78 题（0 行快照变化） ｜ 测试 1976 → 1996

### 一句话

N48 让间隔只比跨车对（同车分段是连续作业，对）。但比较范围还是「按起点排序后的相邻对」，
一跳过同车对，链就断了——`T1#1 — T1#2 — T2` 里 `T1#1` 与 `T2` **从来没被比过**。

### 硬证据：违规被判成满足

```
B—C 区段最小间隔 3。T1 占用 [0,20)，T1 占用 [10,15)，T2 占用 [21,30)，是否满足？
旧 → ENTAILED「2 对相邻占用均满足间隔 3」
     只比了 T1#2(15) 与 T2(21)：间隔 6，够
真 → T1#1 止端 20 到 T2 起端 21 只有 1，不足 3，应当违规
```

这不是误报（N50 是误报超员），而是**把违规说成合规**，方向正好相反、代价更大。

顺带一个口径错：`note` 里的「N 对」用 `len(seq)-1`（窗数减一），不是实际比较的对数。
`T1 [0,20)`+`T1 [10,15)` 两段时 `compared=0`，`note` 却说「1 对……均满足」——这是 N33 修过的
「空真」在 `note` 上的漏网。

### 决策 D-64

| 规则 | 内容 |
|---|---|
| R1 | 文本路径改为**全部跨车段对**（与 KB 路径 N18 的 `all-cross-train` 对齐） |
| R2 | 同车重叠在间隔路径也报（`proof["same_train_overlap"]`，键名与容量路径一致） |
| R3 | 已有跨车违规 → 仍 `REFUTED`；同车重叠只加码 `same_train_overlap` |
| R4 | 无违规但有同车重叠 → `NOT_APPLICABLE` + `same_train_overlap` + `window_fix`，不说「均满足」 |
| R5 | `note` 的「N 对」用 `compared`；`compared==0` 说「没有可比的跨车对」 |
| R6 | KB 路径同构 |

### 为什么不按车合并包络

包络（同车多段取 min 起 / max 止）会把同车两段之间的空档填上，可能凭空造出违规；
全部跨车对既修了漏判，又与 KB 路径一致，还不新造抽象。

### 顺手拆出一个模块

加完之后 `core.py` 826 行，撞了 `test_no_god_module` 的 800 行护栏。把
`_base` / `_seg_label` / `_train_peak` / `_same_train_overlaps` 与 `EPS` 抽到
`src/tfm/check/segments.py`，core 从该模块 re-export（其他模块的
`from .core import EPS, _seg_label` 不用改）。core 回落到 781 行。

### 实测

`examples/29_gap_pairs.py` 八块；`tests/test_n51_gap_pairs.py` 20 项。
`TOTAL=1996 FAIL=0 ERR=0`，exit 0，29 个示例全 `[OK]`。
快照重生成：**78 行 0 变化**（schema 5），六指标一致。

四处旧断言按新语义改写：`test_check.py` 的 `compared`（2→3）、`test_gap_pairs.py` 的
`ENTAILED`（→`NOT_APPLICABLE`）、`test_n48_segments.py` 两处 `violations[0][0]`（`T1#2`→`T1#1`）。

### 不能说的话

不是「间隔检查已完整」（只修了「相邻链断裂」这一种漏判）；
不是「两条路的间隔结论一致了」（窗来源仍不同：库 vs 题面）；
不是「限制 9 已彻底消除」（`min_slack` 差异来源变成窗集合，不是没有）；
不是「同车重叠的题现在判得准」（是把「说满足」换成「不下结论」）；
不是「包络语义已实现」（没做按车合并）；
不是「间隔的违规语义定了」（包住情形仍借用「间隔不足」的说法）。

## N52（D-65/D-66/D-67）：认得出、说得清、读得准

> 日期：2026-12-19 ｜ 题库 78 题（判定 0 变化） ｜ 测试 1996 → 2023

### 一句话

判定逻辑一个字没改，改的是「用户给的值认不认」「重叠该叫什么」「证据里的口径说得清不清」。

### A（D-65）阈值写法：「用户给了，系统说没给」

```
B—C 区段最小间隔为 3。T1 占用 [0,10)，T2 占用 [12,20)，是否满足？
旧 → NOT_APPLICABLE / unbound「题面未给间隔值」
真 → REFUTED（间隔 2 < 3）
```

旧正则 `(?:至少)?\s*间隔\s*(?:至少|不小于|不低于|≥)?\s*(\d+)` 在「间隔」与数字之间不放系词。
补 `为 / 是 / ： / : / ＝ / =` 与 `不少于`，去掉多余的 `(?:至少)?` 前缀（「至少间隔 3」里的
「间隔 3」自己就能匹配）。

同一句 `发车间隔 3` 能命中，纯属末两字就是「间隔」——**不是**同义词支持，写进限制。

### B（D-66）重叠不是「挨太近」

间隔按「前一条止端 → 后一条起端」量，重叠时是负数。旧文案一律说「间隔不足」：

```
T1 占用 [0,20)，T2 占用 [5,10)  →  旧「1 对跨车占用间隔不足 3」
但 T2 整段在 T1 里面：两车同时占着这一段
```

分两类：`overlaps`（actual < −EPS，重叠）与 `tight`（−EPS ≤ actual < need，只是不够）。
措辞三种：只有重叠 → 「这不是间隔不足而是同时占用」；只有不够 → 原话；混合 → 两句都给。
结论句同步：「存在同时占用同一区段的占用对，间隔约束被违反（不是间隔不足）」。

`status` 与 `codes` 不变（仍 `REFUTED` / `space`）：容量允许时同区段共存是合法的（复线），
间隔题通常不给容量，拿不准就不升级成 `CONFLICT`。

### C（D-67）计数口径写进证据

`peak` 按段、`slack` 按列车（N50），口径不同却只靠 `peak_trains != peak` 时才写出来。
改成 `peak_trains` **恒写**、新增 `slack_basis = "trains"`，两条路（文本 / 库）一致。
`peak` 的键名与含义不动——改它要打断 N48–N51 的引用。

### 实测

`examples/30_entry_counts.py` 九块；`tests/test_n52_entry_counts.py` 27 项。
`TOTAL=2023 FAIL=0 ERR=0`，exit 0，30 个示例全 `[OK]`。

快照重生成并逐行比对：**判定类差异 0**（78 行），28 行 `proof_keys` 增加，
新增键只有 `overlaps` / `tight` / `peak_trains` / `slack_basis`，无键删除。

`test_n50_same_train.py` 两条断言按新契约改写（`peak_trains` 恒在）。

### 不能说的话

不是「间隔题的自然语言入口做了」（只认 4 个系词）；
不是「同义词支持了」（`发车间隔` 是子串巧合，且语义不同）；
不是「同时占用已识别为冲突」（只改措辞，`status` 仍 `REFUTED`）；
不是「对向重叠也分得开」（没看方向）；
不是「峰值口径统一了」（仍两套，只是写明）；
不是「证据更完整所以结论更准」（判定没动）。

## N53（D-68）：模糊阈值不能当硬阈值

> 日期：2026-12-19 ｜ 题库 78 题（0 变化） ｜ 测试 2023 → 2040

### 一句话

同一句话里的「约 3」，落在数字前面就被说成「你没给」，落在数字后面就被当成 3 去证伪。
后者会加强结论，先修它；两者现在都拒判。

### 硬证据：一个词的位置决定两种错

| 写法 | 改前 | 性质 |
|---|---|---|
| `最小间隔约 3` | `NOT_APPLICABLE`「题面未给间隔值」 | 归因错：用户给了 |
| `间隔 3 分钟左右` | `REFUTED`，`min_gap=3` | **把「约」当硬约束，可能误判违规** |
| `间隔 3 分钟上下/前后` | `REFUTED`，`min_gap=3` | 同上 |
| `最小间隔 3 多分钟` | `REFUTED`，`min_gap=3` | 「3 多」= 3~4，按 3 判偏严 |
| `最小间隔 3 到 5 分钟` | `REFUTED`，`min_gap=3` | 区间取下界，不说明 |
| `最小间隔 3 以上` | `REFUTED`，`min_gap=3` | **正确**：≥3 |

### 决策 D-68

| 规则 | 内容 |
|---|---|
| R1 | 前置模糊 `约/大约/大概/近似/接近/将近/差不多`、后置模糊 `左右/上下/前后/多/余`、区间 `X 到 Y` |
| R2 | 命中 → `NOT_APPLICABLE` + `vague_threshold`，不再说「题面未给间隔值」 |
| R3 | `以上/不少于/不低于/不小于/至少/≥` 是明确下界，仍当硬阈值（不需要白名单，它们本来就不在模糊表里） |
| R4 | 只在紧邻阈值处判断（匹配内部 / 前 6 字 / 后 12 字），避免 `约束`、`左右两侧` 误伤 |
| R5 | 文案：模糊词 → 「按低一档判违规、按高一档判合规，结论会跟着翻」；区间 → 「下界误报、上界漏报」 |
| R6 | 槽位 `min_gap`，问句要「确切数值」 |
| R7 | `policy`：`vague_threshold → clarify`，进 `PRECEDENCE` |

### 不做「取区间」

按 `[2.5, 3.5)` 算，结论会是「两种读法不同，拒判」——绕一圈还是拒判，却要引入区间阈值语义，
还要动 `proof["min_gap"]` 的标量假设与快照。收益为零。

### 实测

`examples/31_vague_threshold.py` 七块；`tests/test_n53_vague.py` 17 项。
`TOTAL=2040 FAIL=0 ERR=0`，exit 0，31 个示例全 `[OK]`。
题库无模糊阈值题 → 快照 **0 变化**。
`core.py` 791 → 799（第一版 801，超出护栏 1 行，压缩后回落）。

### 踩坑

第一版只覆盖后置模糊：检查放在 `GAP_VALUE_RE.search` 之后，而「间隔约 3」根本匹配不上正则
（`约` 挡在中间），`m is None` 直接走「题面未给」分支，6 个前置用例一个没改。跑探针才看见。
改成 `gap_vague(t, m)`，`m is None` 时单独找「间隔 + 模糊词 + 数字」。

### 不能说的话

不是「模糊阈值处理完了」（11 词表）；不是「中文数字支持了」（`三分钟` 仍不认）；
不是「区间阈值支持了」（区间是拒判）；不是「阈值语义清楚了」（`3 以上` 当 3、`约 3` 拒判）；
不是「误伤已经排除」（只测了三种）；不是「题库覆盖了这条能力」（78 题没有一道）。

## N54 / D-69：题库扩到 84 题，并修掉「库路径绕过模糊检查」

加题的动因不是「题少」：N52 改的是措辞、N53 改的是拒判，两轮下来六指标一个数都没动。
不改评测，「改对了」和「改坏了」长得一模一样。所以加 6 道能**证伪这两轮改动**的题，
而不是再加 6 道同类题。

### 首跑就错 2 道（E2）

| id | 题面 | 期望 | 实际 |
|---|---|---|---|
| gap-14 | `最小间隔约 3` | 拒判 | `NOT_APPLICABLE` ✅ |
| gap-15 | `间隔 3 分钟左右` | 拒判 | `ENTAILED` ❌ |
| gap-16 | `最小间隔 3 到 5 分钟` | 拒判 | `ENTAILED` ❌ |
| gap-17/18/19 | `3 以上` / 包住 / 只是不够 | `REFUTED` | 全对 ✅ |

规律很清楚：走文本路径的对，走库路径的错。探针确认同一句题面，`check_text` 说拒判、
`ask_json` 说满足。

### 根因

`answer() → _kb_check()` 用 `_GAP_RE`（`间隔\s*(\d+)`）从「间隔 3 分钟左右」里抠出 3，
直接 `check_gap_kb(text_value=3.0)`。N53 的守安装在 `core._check_gap`，而这条路根本不经过它。
gap-14 没出事纯属侥幸——`_GAP_RE` 匹配不上「间隔约 3」，回落文本路径被抓。

### 修法（D-69 R1–R6）

守卫装在**入口** `_kb_check`，两个分支各一处，均在调库之前返回 `NOT_APPLICABLE` + `vague_threshold`。
库本身不改：`check_gap_kb(text_value=3.0)` 的语义就是「给我 3 去算」，显式传值即调用方断言那是确切值。

### 顺带发现容量侧更严重

| 题面 | 修前 | 修后 |
|---|---|---|
| `容量 1 左右` | **`CONFLICT`**（说了超容量） | 拒判 |
| `容量 2 左右` | **`ENTAILED`** | 拒判 |
| `容量约为 1` | `unbound`（怪用户没给） | 拒判 |
| `容量为 1` | `CONFLICT` | `CONFLICT`（不变） |

间隔侧是「多说违规」，容量侧是「凭空判超」——后者更坏，用户会照着改运行图。

### 踩坑

1. 前置正则第一版写成「容量 + 系词 + 模糊词 + 数字」，漏了 `容量约为 1`——中文常见语序是
   「约」在前、「为」在后。改成「数字前 4 个非数字字符内找模糊词」，`间隔约为 3` 一并修好。
2. 自检里拿 `snapshot()` 的 rows 去比 `run()` 的 rows，字段集不同，必不相等——像快照过期，其实是我比错。
3. `ask_json` 的 `verdict` 是字符串 `NOT_APPLICABLE`，题库层 `_verdict_of` 才折成 `None`；测试断言
   要认这个差异。
4. 题库禁止同车重名窗（`test_bench_has_no_duplicate_windows`），所以 N50 的同车能力仍然进不了题库。

### 影响面

题库 78→84（62 可判 / 22 不可判），gap 族 16→22，快照 84 行（schema 仍 5），
测试 2040→2060，示例 31→32。字面基线 0.5593→0.5323、坏桩保真率 0.7564→0.7381，
都是**分母变化**，不是行为退化。

### 不能说的话

不是「模糊阈值全解决了」（11 词表、容量无题）；不是「两条路径一致了」（只对齐模糊阈值）；
不是「题库覆盖了 N52/N53 全部能力」（计数口径仍无题）；不是「容量侧处理完了」
（纯文本路径仍说「未给」，`core.py` 799/800 行加不进去）。

## N55 / D-70：两条路径共用同一个阈值正则

### 怎么发现的

N54 加题时顺手把「不少于 3」「是 3 分钟」也塞进探针，两条都返回 `unbound`（题面未给）。
可这两个写法 N52 明明支持——题面写窗时判 `REFUTED` 判得好好的。

### 根因

```
core       GAP_VALUE_RE = 间隔\s*(?:为|是|…)?\s*(?:不少于|…)?\s*(\d+)
answer.py  _GAP_RE      = 间隔\s*(\d+)
```

`_kb_check` 用 `_GAP_RE` 抽 `text_value`，抽不到就给 `None`，库回 `unbound`，回落文本路径；
文本路径没窗又给不出结论，最后停在「题面未给」。同一句话，换个数据来源，结论从「违反」变成「你没给」。

### 修法（D-70 R1–R6）

正则的家搬到 `segments.py`：`GAP_VALUE_RE` 已有，新增 `CAP_VALUE_RE`。`answer.py` 的
`_CAP_RE` / `_GAP_RE` 不再自己定义，直接赋值成同一对象；`core._check_capacity` 的内联正则
也换成 `CAP_VALUE_RE`。名字全保留——删名字是另一件事。

### 两个当场踩到的坑

1. `CAP_VALUE_RE` 第一版把系词写成必选 `(?:为|上限为|是|＝|=)`，立刻把 `容量 1 左右`
   从「模糊拒判」打成「未给」。探针两分钟抓到，改回可选。**改共用正则必须把所有受影响的题面全跑一遍。**
2. `core.py` 加一行注释就 800/800（护栏是 `> 800` 才红）。把注释压到行尾回到 799。

### 题库 84 → 90

`将近 3`、`3 余分钟`（词表剩下的词）、`不少于 3`、`是 3 分钟`（明确下界 + 库路径）、
`容量 1 左右`、`容量约为 2`（容量侧模糊，N54 修了一直没题）。

故意配了 2 道**可判**题（`不少于 3`、`是 3 分钟`）：全加拒判题只会把分母做大，指标更好看而不更有信息量。

### 测试设计的一处调整

N54 的测试写死了 `len(CASES) == 84`、`(62, 22)`、快照 84 行，这轮一扩全红。
改成不变量：`>= 84`、`n_answerable + n_unanswerable == n_total`、快照行数 == 题数。
具体数字交给台账测试守——否则每轮都要把断言改成「和现状一样」，那就失去守值意义了。

### 影响面

题库 90（64 可判 / 26 不可判），gap 17/9，capacity 21/8；字面基线 0.5323→0.5156；
坏桩 0.7381→0.7111（64/90）；测试 2060→2076；示例 32→33；快照 90 行；core 799。

### 不能说的话

不是「阈值解析统一了」（统一的是正则对象）；不是「两条路径一致了」（只有阈值）；
不是「词表覆盖完了」（11 词里 5 个有题）；不是「中文数字支持了」；不是「坏桩退化」（分母变化）。

## N56 / D-71：一张接触图，五处判据收成一处

### 怎么发现的

N49 留下的老账只有一句：「`_overlaps` 与 `_peak` 两套判据仍未统一」。
这一轮先去看「间隔路径怎么描述交叠」，一看就发现它在拿**间隔的负值**当交叠长度：

```
T1 [0,20)、T2 [5,10)，最小间隔 3
正文：1 对跨车占用在时间上重叠（最严重一处交叠 15）
真值：两者同时在段里的时间是 5
```

题库里 90 题有 3 题走到这条分支（gap-01 / gap-11 / gap-18），**三题的数都是错的**：
8 说成 4、15 说成 5。`render.py` 也同样错，因为它也是 `-actual`。

### 根因

「同时在段里」被算了五遍：`_overlaps`（长度）、`_touches`（零点）、`_peak`（采样）、
`_train_peak`（再采样）、`_same_train_overlaps`（第三遍成对循环）；间隔路径另起一次
排序比较；渲染再算一次。同一件事五份实现，口径迟早分家——这次分家的是「长度」。

### 修法（D-71 R1–R8）

- `segments.contacts(iv)` 是唯一来源，返回 `Contacts(peak, train_peak, pairs, touches, same)`。
- 候选只有两类：断点（瞬时）与相邻断点之间的中点（有长度）。这是 Helly 性质的构造性版本：
  区间两两相交必有公共点，所以不需要对每一对区间单独求交。
- `_overlaps` / `_touches` / `_peak` 名字全保留，退成薄封装——测试与示例还引用它们。
- 间隔路径证据加 `pairs` / `touches`，与容量路径**同名同义**；`overlaps` / `tight` 照旧
  （那是「差多少才够」，不是「同时占多久」）。
- `gap_note` 加关键字 `contact`：有图就用真值，没图走旧措辞（兼容老调用点）。
- 渲染从 `pairs` 读长度，不再自己算。

### 差分测试当场抓到第二个 bug

写完 `contacts`，第一件事是拿旧实现做差分。第一次跑就红了：

```
T1 [7.5,10.5]、T2 (7.5,10.5]、T3 [4,7]、T4 [5,8)
旧峰值 2，新峰值 3
```

`(7.5, 8)` 上三段同时占用，但四段的中点 9 / 9 / 5.5 / 6.5 一个都没落进那一段——
旧 `_peak` 只采样「每条区间自己的中点」，会漏。`peak_trains` 同一套采样，同理会漏一列车，
容量说「未超过」时就可能漏报。细网格采样（步长 0.0003）与最大团枚举两个独立判据都给出 3。

这条写进了 `tests/test_n56_contacts.py::TestMissedPeak`，也是设计文档 §10 的「回填」之一：
设计里我写的是「差分逐项相等」，实测峰值只能保证「不小于」。

### 一条测试本身是错的

`test_n52_entry_counts.py` 里 `assert "重叠 15" in text`——它照着当时的错误输出写的期望值。
这不是"过时"，是把 bug 钉成了正确。已改成 5 并注明。

### 影响面

- 判定：**一个都没变**（3 题仍 REFUTED，各族 verdict/action 全同）。
- 快照：4 行 `proof_keys` 变（gap-01/11/18 加 `pairs`，bnd-06 加 `touches`），指标全同。
- `core.py` 799 → 775；`segments.py` 193 → 245。
- 测试 2076 → 2114，示例 33 → 34，题库 90 不变。

### 不能说的话

不是「判据只剩一套」（`overlaps` 与 `pairs` 是两个问题）；不是「支持方向了」（方向切分没进图）；
不是「峰值口径统一了」（按段与按列车故意不同）；不是「性能优化了」（复杂度未变）；
不是「题库覆盖了包含关系」（gap-18 本来就覆盖，只是过去算错）。


## N57 / D-72：口径要从题面说出来，方向仍只从库里读

**怎么发现的。** N56 收尾后想「按方向各建一张接触图」，先写探针（一次性脚本，已随交付清理）：
三列车（T1、T2 上行，T3 下行，容量 2），问两句只差「按方向计」四个字。

    题: BC 区段容量 2，按方向计，是否超容量？   → CONFLICT  peak=3  pairs 含 T2#1∩T3#1
    题: BC 区段容量 2，是否超容量？             → CONFLICT  peak=3  pairs 含 T2#1∩T3#1

逐字不同，结果逐位相同。查代码：`_kb_check` 调 `check_capacity_kb` 时**从来没传** `direction_aware`——
N20 把它做成程序参数，自然语言入口根本按不到那个开关。用户写在题面里的口径，系统没看见。

**根因。** 三层：① 开关只在代码里（`answer.py` 的调用点）；② 方向分支里 `_peak / _train_peak / _overlaps / _same_train_overlaps` 各调一遍，一张图建四遍，N56 好不容易收到一处，方向分支原地踏步；③ `pairs_all` 无方向标签、无 `touches`、无 `train_peak_by_direction`，想按方向看证据只能再算一遍。

**改法（D-72，R1–R8）。** 口径词窄名单（`按方向 / 分方向 / 单方向 / 单向 / 上下行分别`），**「上行」「下行」不算**——那是在描述某列车；方向仍只从 `Travels` 读，读不到照旧 `direction_unknown`。方向分支每方向建一张 `contacts(iv)`，证据加 `pairs_by_direction` / `train_peak_by_direction`，扁平 `pairs` 只收同方向对（跨方向的对写进「交叠」等于同时说「峰值 2」和「三车并发」）；非方向分支也从五个封装收成一次建图，`kb.py` 不再引用那四个名字。

**结果。** 实战 3→2、`CONFLICT`→`ENTAILED`；反向题（不说口径）仍旧 `CONFLICT`——两个结论第一次分得开。快照 **90 行 0 变化**：没有一题写口径词，六指标全 1.0 不变。这是这一轮的诚实边界：能力接上了，题库还没覆盖它，留 N58 补题。

**偏差与踩坑。** ① `pairs` 元素是 4 元组 `(a,b,lo,hi)`，差分测试第一版按 2 元组断言，红灯；② 「题面窗 + 按方向」实测拒判 `direction_unknown`，最初写成「三种结果都算过」的松断言，已收紧；③ `verifiable.py` 里 gap-18 的 `why` 写「间隔 −5」，实际 `15−30 = −15`、真实同时占用 5，本轮一并改正；④ `kb.py` 652→661 行（估 655），仍在自设 700 线内；⑤ **发现 N56 漏改 README 的测试数**（还写着 2076），已一并改为 2127。

**不能说的话。** 不是「方向识别了」（识别的是口径词）；不是「复线能力上线了」（复线是假定，题面带窗就用不了）；不是「题库覆盖了方向口径」（0 题）；不是「否定句也支持」（`不按方向` 会被当成 `按方向`）；不是「性能优化了」（只是少建几次图）。


## N58 / D-73：缺方向的时候，得说清缺的是哪一段

**怎么发现的。** N57 让「按方向计」真的生效，紧接着加题：`dir-cap-03`（T1 有方向、T2 没有，容量 2，按方向计）。
首跑六指标里唯一掉下来的就是澄清可行动率：**0.963（26/27）**。查那条题：`action=clarify`，但 `clarify=[]`，正文只有「本次不作答」——
拒判是拒了，用户却拿不到一句能回答的话。

**根因。** 顺着往下挖出四层：① `direction_unknown` / `direction_malformed` 从没登记进 `CODE_POLICY`，`action_for` 返回 `explain`；
② 该结论没有可解释的正文，落到 `answer.py` 兜底 `refuse`；③ 四处拒判点（容量/间隔 × 库窗/题面窗）构造 `CheckResult` 时都没传 `missing`，
`note` 也只写「有段方向未知」；④ 就算说了槽位，`direction` 也不在 `SUPPLIABLE` 里，真去补抛的是裸 `ValueError`，**拒收不落记录**。

**改法（D-73，R1–R8）。** 四处拒判都挂 `direction` 槽位（一问一段，不缺的不问），正文点名「（T2 第 1 段）」，`proof` 分写
`missing_direction` / `malformed_direction`——「库里没这条」和「写了但读不懂」分开报。两个码登记为 `clarify`，
`PRECEDENCE` 排在 `same_train_overlap` 之后、`kb_disagrees` 之前。`direction` 进 `NEEDS_LIBRARY`：能问、不代劳；
那条分支改抛 `SupplyRejected("needs_library", …)`，并把 `needs_library` 加进 `SUPPLY_REJECTS` 闭集——拒收也是对话的一部分。

**结果。** 澄清可行动率回到 **1.0（27/27）**；六指标全 1.0。题库 90→93（66 可判 / 27 不可判）：`dir-cap-01/02` 是一对，
同一组数据、同一句「按方向计」，只改容量，结论一正一反——证明「按方向 ≠ 放水」。分母变了，所以字面基线 0.5156→**0.5152**、
坏桩 0.7097（66/93），都不是行为变化。

**偏差与踩坑。** ① 本轮**先改代码后写设计**（顺序反了，已写进 `docs/N58_DESIGN.md` 文首与 §9）；② 7 个红灯逐个看，
全是**分母**与**闭集**：93 题、66/27、`dir-cap-03` 要登记进不可判集合、新槽位要进槽位闭集、`PRECEDENCE` 差额集合要加两码；
③ `SupplyRejected` 第一版没触发，才发现裸 `ValueError` 那条老路；④ 示例第 1 段第一版拿改后的正文冒充「改前」，自相矛盾
（一边说「一个车名都没有」，一边印着「T2 第 1 段」），改为照抄 D-72 版本的字面量并标注；⑤ 槽位问句多一个空格，四处统一。
`kb.py` 661→686 行，仍在自设 700 线内；`core.py` 775 不动；`dialog.py` 376→384 行。
⑥ **自检抓出两处「说了没做」**：`direction_malformed` 只有 2 元组、没有建议动作；`SupplyRejected` 抛在 `try` 之外、`turns` 里没有 `reject` 记录。两处都已补，顺带把 `NEEDS_CALIBER` 那条老分支也改成同一形状（新增理由码 `needs_caliber`）。

**不能说的话。** 不是「方向可以补了」（`direction` 不在 `SUPPLIABLE`，答了会被拒收）；不是「六指标没变」（数值没变，分母 90→93）；
不是「题库覆盖了方向缺失的所有形态」（只覆盖「某车没写」「某车写坏」，`Travels` 重复声明、方向与占用窗矛盾都没题）；
不是「拒判都点得名」（只有方向这一类点了名）；不是「澄清一律可行动」（只统计「有名字有问句」，不代表答了能收敛）。

## N59 / D-74：方向能补，但补的是事实不是一句话

**怎么发现的。** N58 收尾时写进 HANDOFF 第 28 条的限制是「方向这一格能问、不能补」。可 N58 的问句本身是有答案的
（「T2 第 1 段属于上行还是下行」），用户照着答「上行」——系统回一句 `needs_library`：数据不够，请去改库。
**问了又不听**，那一轮多轮对话是假的。先写 `docs/N59_DESIGN.md`（先设计后编码，本轮才真正做到），
再动手。

**根因两条（E3 + E2 探针）。** ① 补全层只有一条通道 `_sentence`：往题面**追加一句陈述**；而检查层的方向只从
`Travels/3` 事实读，中文读不出来——所以「方向」不是陈述，是事实。② 槽位里只有 `target=Section_BC` 和一句人读的 `ask`，
**没有车名**，补全层就算想加事实也不知道给哪列车加。探针 P1–P3 实测：现状 `supply("上行")` → `reject: needs_library`；
手工加 `Travels(T2,Section_BC,"up")` 后容量 2 → `ENTAILED`（峰值 2）、容量 1 → `CONFLICT`；加 `"down"` 后容量 1 → `ENTAILED`
（up 1 / down 1）——**容量 1 时方向真能改变结论**，据此设计 `dir-cap-04`；P3 还抓到一个隐患：库里已有 `down` 再加 `up`，
`direction_of` 仍返回 `down`、结论照旧 `ENTAILED`——**静默忽略**，所以补全层必须先查冲突再 `add`。

**改法（D-74，R1–R8）。** 新增 `SUPPLIABLE_FACT = ("direction",)`：能补，但补的是事实，与 `SUPPLIABLE`（追加一句话）分属两条通道；
`direction` 从 `NEEDS_LIBRARY` 移出。槽位增 `train`（`_slot(..., train=)`，`core._slot` 加 `**extra`），车名是数据不是正则。
词表窄到 6 个写法（`up/上行/上行方向`、`down/下行/下行方向`，去空白转小写**全串**匹配），`T2 是上行` 拒收 `no_direction_word`
——宁拒不猜，不再造一个中文解析器。落地方式是 `store.snapshot()` 上 `retract(旧)` + `add(新)`：**只活在会话**，调用方库一个字不改。
已有相反方向 → `direction_conflict` 拒收并报出原值；已有同值 → 不加、照旧重判、caveat 说「本来就有」；写坏（`sideways`）→ 替换并在
caveat 里承认「原来那条读不懂」。`turns` 落 `{"role":"supply","slot":"direction","fact":...}`。

**结果。** 四种情形实测全通：容量 1 答上行 `CONFLICT`、答下行 `ENTAILED`；`T2 是上行` → `no_direction_word`；
会话中途库被外部改成相反值 → `direction_conflict`（不覆盖）；库写坏 → 替换后 `ENTAILED`。题库 93→94
（`dir-cap-04` 同数据、容量 1，`dir-cap-03` 加 `supply`），六指标仍全 1.0，`n_suppliable` 6→8，收敛率 1.0（8/8）；
字面基线仍 0.5152（34/66），坏桩 66/94=**0.7021**（分母变化）。测试 2144→**2180**，示例 37。

**偏差与踩坑。** ① 设计里写 `_normalize_direction` / `_supply_direction`，实现成名 `_direction_word` / `_travels_text` /
`_supply_fact`（为将来第二种 fact 预留）；② 设计说「去空白」，实现连内部空白一起去，比设计略宽；③ `_travels_text()` 第一版方向值
**没加引号**，`parse` 把它读成变量、`add` 抛「事实必须是地面项」——方向值必须写成 `"up"`；④ 新测试首跑 1 红：`_direction_word`
抛 `SupplyRejected` 时**没落 reject 记录**（`turns[-1]` 还是 `ask`）——N58 修过同类问题，新通道又犯一遍，已补 try/except；
⑤ 新增设计里没写的码 `no_train`（槽位缺车名时拒收），正常流程不可达，是守卫；⑥ `direction_conflict` 也只在
「会话进行中外部改 store」时可达，**保留为防御性守卫**，是否改成「允许覆盖并记录」见 `docs/N59_DESIGN.md` §8。
行数：`dialog.py` 487、`verifiable.py` 748、`core.py` 780（800 线内）、
`kb.py` 690（700 线内）、`direction.py` 129。

**不能说的话。** 不是「系统读懂了中文方向」（只是 6 个写法的全串匹配）；不是「方向补全写回事实库了」（只活在会话快照）；
不是「多轮能一次补齐所有缺方向的车」（一次一格）；不是「冲突会自动消解」（只报不改）；不是「性能没影响」（每补一格重判全题，本轮没测开销）；
不是「题库覆盖了方向的所有形态」（只加了 1 题，`Travels` 重复声明、方向与窗矛盾仍无题）。

## N60 / D-75：「不按方向」被当成了「按方向」

**怎么发现的。** N57 把口径词接上 `direction_aware` 时只写了一行：`dir_aware = _DIR_RE.search(text) is not None`。
`search` 只问「有没有出现」，不问前面有没有「不」。写 N59 的「不能说的话」时列了一条「否定句也支持不了」，
本轮回头去看，发现它不是「支持不了」，而是**支持反了**：三列车两上一下、容量 2，合并峰值 3；
但「不按方向计」命中「按方向」，系统按方向算成 2，一条超容量答成「不超」（E2，P1）。

这是本项目第一次遇到「**该报的不报**」——前几轮修的都是「把合规说成违规」或「说不清硬说」，
至少还会拒判、会说错话；这一次不报错、不拒判，结论看上去干干净净。

**改法（D-75，R1–R7）。** 口径从「有没有词」升级成四值 `direction_scope()`：
`per_direction`（说了且没被否定）/ `merged_explicit`（被否定）/ `conflict`（又要又不要）/ `default`（没提）。
否定式用「8 个否定词 + 至多 3 个非标点字符 + 口径词」的窗口识别，够「不要再按方向」、不跨逗号；
口径词表顺带补上 `区分方向` / `区分上下行` / `上下行分开`（以前不认等于悄悄按合并算）。
`merged_explicit` 与 `default` 走同一条计算路径，但必须留痕：`proof.direction_scope`、`note`、
`caveats` 三处都写「按你说的合并算」——否则用户无法确认系统有没有听。自相矛盾不替用户选：
`direction_scope_conflict` 登记为 `clarify`，给出槽位 `direction_scope`（「按方向 / 不按方向」）。

**补全这层是本轮最花心思的地方。** 口径不是数值、不是事实，而是**改口径**：直接往题面追加一句
「不按方向计」，题面里两个口径仍然同时在场，重判还是 `conflict`——正是 N59 修掉的「答了还在问同一格」。
所以 `dialog._supply_scope()` 先 `strip_scope()` 摘掉题面里原有的口径说法（含否定前缀与尾巴上的「计」），
再把他选的那一句写回「，是否」之前。`strip_scope` 只摘口径、不动「T1 上行」这种描述列车的方向。

**结果。** P1/P3 六种否定写法全部 `CONFLICT`（峰值 3）；P5 自相矛盾从「静默取肯定」改成问一句，
答「不按方向」→ `CONFLICT`、答「按方向」→ `ENTAILED`、答「看情况」→ `no_scope_word` 拒收；
P8「题面自带窗 + 不按方向」从「拒判要方向」改成按题面窗合并算 `CONFLICT`（N57 老限制的否定那一侧）。题库 94→98
（`dir-neg-01…04`），69 可判 / 29 不可判，`n_suppliable` 8→9，六指标仍全 1.0，字面基线 0.5152→**0.5072**（35/69）、
坏桩 0.7021→**0.7041**（69/98）。测试 2180→**2213**，示例 38。

**偏差与踩坑。** ① 设计里估「97 题」，实际 98——我按 3 题估，落地是 4 题（多加了题面窗那题），
预估表原样保留、差额写进 §9；② `_SCOPE_WORDS` 与 `_DIR_RE` 必须同源（`_DIR_RE` 由词表拼出），
否则 `strip_scope` 摘得掉、识别认不出；③ `_scope_choice` 必须先查「合并」——「不按方向」里含「按方向」，
顺序反了就把否定读回肯定，正是本轮要修的错；④ 第一版把口径矛盾登记成 `refuse`，跑题库才发现澄清可行动率掉到
0.9655：**拒判不给槽位**就是 N38 修过的老毛病，改成 `clarify` + 槽位后才回到 1.0；⑤ `Answer.slots` 是编译路径
的字段，检查路径的槽位在 `clarify` 载荷里，测试第一版断言错对象。
行数：`answer.py` 619、`dialog.py` 546、
`policy.py` 102、`contract.py` 205、
`verifiable.py` 769。

**不能说的话。** 不是「系统理解了否定句」（8 个否定词 + 3 字窗口）；不是「双重否定也支持」（`不能不按方向` 会读反）；
不是「口径矛盾会追问到底」（只给一个槽位、一轮一答）；不是「题面自带窗也能按方向算了」（按方向那侧照旧拒判）；
不是「间隔路径也验证过了」（代码共用，但题库只在容量侧加了题）。

## N61 / D-76：连补两次，第一次的补丁不能丢

**起因。** 把「两列车都缺方向」照着用户会走的路径走一遍，得到一个死循环：`ask` 报缺 T2、T3；答「上行」后只剩 T3；答「下行」后**又缺回 T2**。永远收敛不了，而每一轮都「正常」地回一句「还缺一格」——用户不会以为系统坏了。

**根因一行。** `dialog._supply_fact` 每次都 `store2 = self.store.snapshot()`。N59 的设计写的是「只活在**本次会话**」，实现做成了「只活在**本次调用**」。差一个字，差一整条多轮能力。

**改法。**

1. 会话持有 `_overlay`（惰性 `snapshot()`），`_facts_base()` / `_store_now()` 取它；补丁落在这张上，冲突判定与 `raw_of` 也读它——否则第二轮补同一列车会看不见自己上一轮的补丁。
2. `supplied_facts` 报**全量**（补入顺序，新的在末位），`turns` 里逐条留。
3. N60 留的双重否定接走：`_DOUBLE_NEG_RE`（两层否定 + 至多 2 字 + 口径词）→ `direction_scope` 增第五值 `ambiguous`；新码 `direction_scope_ambiguous` 登记为 `clarify`，复用 `direction_scope` 槽位，`PRECEDENCE` 放在 `direction_scope_conflict` **之前**（更保守：读不准优先于矛盾）。
4. `merged_explicit` 的 caveat 从 `kind == "capacity"` 分支提到通用块——间隔题以前明明在 `proof` 里留了 `merged_explicit`，正文半个字不说。

**实测。** 两车连补 `explain / ENTAILED`，`supplied_facts` 两条，原库 4 条未动（叠加层 6 条）；`不能不按方向` → `clarify`/`direction_scope_ambiguous`，答「按方向」`ENTAILED`、答「不按方向」`CONFLICT`；间隔题 caveats 两条（补上「题面明说不按方向」）。题库 98→99（69 / 30），`n_suppliable` 9→10，六指标全 1.0，字面基线 0.5072 不变，坏桩 0.7041→0.6970（69/99）。测试 2213→**2232**，示例 39。

**偏差与踩坑。**

1. 设计 §2 R4 说「双层否定 → ambiguous」，实现时才发现顺序要紧：`ambiguous` 必须先于 `conflict` 判定，否则「不能不按方向，也按方向计」会被读成矛盾——结论一样是问，但码不对、建议动作也不对。
2. 自检里 `snapshot()` 的身份换过一次理解：它是 `FactStore` 不是 dict（`len()` 能过、迭代出来是 `Fact`）。测试里用 `facts()` / `keys()`，别拿它当映射。
3. `converse()` 的 `answers` 给 list 表示「同一格多条」，不是「多格依次」。两车缺方向不属于这个形状——测试里改成逐次 `supply`，别硬套。
4. 快照重生成时 `dir-neg-03` 的 `proof_keys` 多了一个 `scope`：那是 `_kb_check` 统一写进 proof 的留痕（有意的）。核对快照要按 id 逐行比，不能只比行数。
5. 行数：`dialog.py` 546→563，`answer.py` 619→640，`policy.py` 102→114，`contract.py` 205→207，`verifiable.py` 769→775，`test_n61_session_overlay.py` 192，`examples/39_session_overlay.py` 98。

**不能说的话。** 不是「系统理解了双重否定」（只是数了两层否定就停下问）；不是「一次能补齐所有缺方向的车」（仍是逐轮）；不是「补的方向写回库了」（只在会话叠加层）；不是「间隔路径的口径也验证过结论」（本轮只补 caveat，题库仍只有容量侧）；不是「性能没问题」（overlay 每轮判完即弃，没测开销）。

## N62 / D-77 「只算上行」不再算成两方向一起算

**一句症状。** 库里 T1、T2 上行、T3 下行，用户问「BC 区段容量 2，只算上行，是否超容量？」——上行是 2、容量是 2，不超。系统答「超容量」，峰值报 3。

**为什么会这样。** N57 只做了「按方向计」：两侧**各自**跟容量比、任一侧超就报。它假设用户要么全算、要么分开算。而「只算上行」是第三种意思——**另一侧根本不参与**：这一侧 2 = 2 就够，下行的车在这句话里不存在。旧实现没有这个第三种，只能落回合并峰值，于是一条可放行的运行图被判成违规（**假违规**）。假违规比漏报更难被发现：用户会去改运行图，而不是怀疑系统。

**改法（四步，都在不动检查层签名的前提下）。**

1. **认话**：`direction_filter(text)` —— `(?:只|仅)\s*(?:算|看|统计|计|考虑|管|问)?\s*(上|下)行`，动词可省，返回 `"up"` / `"down"` / `None`。窄词表，不认就不认（`按方向计` 不算过滤器）。
2. **剔窗**：`_filter_windows(store, section, want)` 在**快照副本**上把别的方向的占用窗剔掉，返回 `(过滤后库, kept, dropped, missing)`。缺方向的车**不进**过滤库、同时记进 `missing` —— 不能默默当空集（那会变成「都满足了」）。
3. **缺就先问**：任一列车没写方向 → `direction_unknown`，逐车挂 `direction` 槽位（带 `train=`）。用户答「上行」后，N61 的叠加层把它落进快照，重判即 `ENTAILED`。
4. **空就问，不给满足**：剔完这一侧一条窗都没有 → `direction_filter_empty`（`clarify`，槽位 `occupancy`）。空集说「满足」是空真——最容易被当成通过的那种错。

证据三处：`proof.direction_filter` / `kept_trains` / `excluded_trains`；`note` 与 `caveats` 点名「T3 是下行，没有参与」。与「按方向」同时出现时过滤器优先，并在 `note` 里写明「两者不叠加」（不报冲突：过滤器更具体）。

**实测。** `容量 2，只算上行` → `ENTAILED`（`peak=2`、`kept=[T1,T2]`、`excluded=[T3]`）；同数据不声明 → `CONFLICT`（`peak=3`）；`容量 1，只算上行` → `CONFLICT`（2 > 1，过滤不放水）；`只看上行` / `仅上行` / `只算上行的车` 三种写法同结论；间隔题（上行隔 10、下行插中间隔 1）不声明 → `REFUTED`，只算上行 → `ENTAILED`；缺方向 → `clarify` + 槽位，补「上行」→ `ENTAILED`；上行空 → `clarify` `direction_filter_empty`。题库 99→103（72 / 31），`n_suppliable` 10→11，六指标全 1.0，字面基线 0.5072→**0.5139**（37/72），坏桩 0.6970→**0.6990**（72/103，`wrong_side=0`）。测试 2232→**2253**，示例 40。

**偏差与踩坑。**

1. **基线预估错方向**：加了两道期望 `ENTAILED` 的题，而「永远答满足」的基线会**答对**它们——基线从 0.5072 抬到 0.5139。加题不等于更难，得看新题期望哪一边。
2. **`仅上行` 一开始不认**：正则里动词是必需的。改成可省后才生效；`按方向计` 仍返回 `None`，没误伤。
3. **`direction_filter_empty` 忘了登记 `CODE_POLICY`**：码写进了 `codes`，答案层却兜底 `refuse`（正文「本次不作答」）。登记后才是带 `occupancy` 槽位的问句——这条和 N58 的 `direction_unknown` 是同一个坑，说明「新码必须登记」这条护栏得靠 `test_explain` 的差额集守住，而差额集本身也要同步。
4. **`verifiable.py` 涨到 804 行**，被 `test_architecture` 的 800 行护栏拦下；压注释回 800 整。题库文件正在变成第二个 god module，下一轮扩题前应先按方向拆出一个 `cases_direction` 模块（尚未做）。
5. **`只算下行` 但下行只有 1 列车** → `NOT_APPLICABLE`（N46 单窗规则要问「还有别的车吗」）。不是过滤器坏了，但夹具必须让被保留的一侧有 ≥2 列车，否则测不到过滤器。
6. 行数：`answer.py` 640→774，`policy.py` 114→114（净增 5 行、压掉旧注释同数），`contract.py` 207→214，`verifiable.py` 775→800，`test_n62_direction_filter.py` 181，`examples/40_direction_filter.py` 82。

**不能说的话。** 不是「系统理解了方向语义」（三段词表正则）；不是「只算上行时不会误判」（只保证剔掉别的方向，本方向内仍按容量/间隔那套）；不是「空集说满足也算对」（本轮明确不给）；不是「否定式过滤也支持」（`不把下行算进来` 不认）；不是「性能没问题」（每次过滤重建一张快照，没测开销）。

## N63 / D-78 「不把下行算进来」——同一件事的另一种说法

**一句症状。** 库 T1、T2 上行、T3 下行，容量 2。问「不把下行算进来，是否超容量？」——上行 2 = 2，不超。系统答「超容量」，峰值 3。换成「只算上行」才对——N62 只接了那一种说法。

**还藏着更坏的一种。** 问「只算上行，不把上行算进来」——两句指向相反，系统听了前半句，照样给出「不超」的确定结论。用户没有任何线索知道自己的话被理解成了什么。这与 N60 的口径矛盾同族：一句要、一句不要，系统只挑了一半。

**改法（三层）。**

1. **认第二种说法**：`direction_filter_detail(text) -> (保留哪一侧, 说法)`。`only`（只算）+ 三条 `exclude` 句式（`不把/别把…算进来`、`排除/剔除/去掉/不计/不算 + 方向`、`方向 + 不算/不计/排除/除外`）。`both` = 两种都说且同侧；`conflict` = 指向相反。`direction_filter()` 保持返回 `up`/`down`/`None`，旧调用方与测试不动。
2. **矛盾就停**：`direction_filter_conflict` → `clarify`，槽位 `direction_filter`，问「这句到底只算上行，还是只算下行」。**不替用户选**。
3. **措辞跟着说法走**：`proof.direction_filter_via` + `note`/`caveat` 换话——用户说「不把下行算进来」时，别把他的句子复述成「只算上行」。

**防误伤。** 「不按方向计」不含「上行/下行」，三条排除式都要求否定词后紧接方向词 → 不会命中，仍走 N60 的 `merged_explicit`（实测仍 `CONFLICT`、峰值 3）。

**实测。** 三种排除说法都 `ENTAILED`（峰值 2、`excluded=[T3]`）；`容量 1，下行不算` → `CONFLICT`（2 > 1，不放水）；`最小间隔 3，排除下行` → `ENTAILED`，同题不声明 → `REFUTED`；`只算上行，不把下行算进来` → `via=both`、`ENTAILED`；`只算上行，不把上行算进来` → `clarify`/`direction_filter_conflict`；`不按方向计` → 仍 `CONFLICT`。题库 103→107（75 / 32），`n_suppliable` 仍 11，六指标全 1.0，字面基线 0.5139→**0.5200**（39/75），坏桩 0.6990→**0.7009**（75/107，`wrong_side=0`）。测试 2253→**2278**，示例 41。

**偏差与踩坑。**

1. **两个 800 行护栏同时报警**：`answer.py` 832 行、`verifiable.py` 819 行。前者把口径/过滤器读法搬进 `src/tfm/explain/direction_text.py`（752 / 102 行），后者把方向族 17 题搬进 `src/tfm/bench/cases_direction.py`（722 / 121 行）。这是本轮最大的结构性变化，不是加功能。
2. **拆分脚本把文件切坏了**：先 `str.replace`（变长）又用替换前的索引切片，`verifiable.py` 被切掉一段并 `SyntaxError`；没有 git，只能照设计段落补回 `abs-01`/`abs-02`/`dir-neg-05`，再靠「107 题、id 无重复、`abs-*` 与 `cap-2*` 齐」三条校验确认复原。教训写在下面第 6 条。
3. **槽位闭集拦下了新槽位**：`direction_filter` 既不可补、也不是改库，于是新增 `NEEDS_CHOICE`（能问、明确拒收 `needs_choice`，理由「本层不改写你的题面」）。设计里没预见到这一层。
4. **`test_n57` 钉死了 `_DIR_RE` 的位置**：搬走后必须同步改断言，否则「只有一份正则」这条守卫会自己失效。
5. **单窗会伪装成过滤器失效**：`只算下行` 且下行只 1 列车 → N46 单窗拒判（`code=unbound`，正文问「还有别的车吗」）。夹具与题面都避开这种组合。
6. 行数：`answer.py` 832→752、`direction_text.py` 102（新）、`policy.py` 114→118、`contract.py` 214→220、`dialog.py` 562→576、`verifiable.py` 800→722、`cases_direction.py` 121（新）、`test_n63_negative_filter.py` 157、`examples/41_negative_filter.py` 79。

**不能说的话。** 不是「系统读懂了否定」（三条正则 + 一张方向词表）；不是「所有排除说法都支持」（`下行先不管`、`把下行放一边` 不认）；不是「矛盾会追问到底」（一格一轮，且答了也不改库，直接 `needs_choice` 拒收）；不是「过滤后结论一定对」（只保证剔掉另一侧）；不是「性能没问题」（每次过滤重建一张快照）。

## N64 / D-79 「先不管」「放一边」也是同一件事

**一句症状。** 库 T1、T2 上行、T3 下行，容量 2。问「下行先不管，是否超容量？」——上行 2 = 2，不超。系统答「超容量」，峰值 3。换成「下行不算」才对——N63 只接了「算 / 考虑」这一族说法，`先不管` / `放一边` / `忽略` 一个都不认。

**这是第三次同类回归。** N62 接了「只算上行」，N63 接了「不算下行」，N64 又冒出「先不管」——每次都是「用户换个说法，系统悄悄退回合并，把峰值 3 判成超容量」。词表这条路的天花板在这里暴露得很清楚。

**改法（三层）。**

1. **扩词表（R1）**：①′ 新增处置式 `把下行放一边`（**没有否定词**，靠「放一边/搁置/撇开」表达）；② 动词加 `不管/不看/忽略/抛开/搁置/撇开/不用管/别管`；③ 尾巴加 `先不管/先不看/先不计/先放着/放一边/放一放/搁置/撇开/抛开/不计入/不参与/不用管/别管/不管了`。
2. **「不管」单列（R2）**：它是连词也是排除动词。负向断言必须挂在方向词之后，否则 `不管下行怎样` 会被当成排除——实测会答 `ENTAILED`（峰值 2），而正确答案是 `CONFLICT`（峰值 3），属于「该报的不报」。
3. **读不准就问（R3）**：题面同时出现方向词与排除语气词、三条正则一条都没命中 → `direction_filter_unclear`（clarify，槽位 `direction_filter`，`NEEDS_CHOICE` 能问不能补）。针对的是 `先不管那些车，上行这边容量 2` 这类：说了要剔除却说不出哪一侧。

**实测。** `下行先不管` / `把下行放一边` / `忽略下行` 全部 `ENTAILED`（峰值 2、`excluded=[T3]`）；`容量 1，把下行放一边` → `CONFLICT`；`最小间隔 3，忽略下行` → `ENTAILED`，不声明 → `REFUTED`；`不管下行怎样` → 仍合并 `CONFLICT`（峰值 3）；`先不管那些车，上行这边容量 2` → `clarify`/`direction_filter_unclear`。题库 107→111（78 / 33），`n_suppliable` 仍 11，六指标全 1.0，字面基线 0.5200→**0.5256**（41/78），坏桩 0.7009→**0.7027**（78/111，`wrong_side=0`）。测试 2278→**2310**，示例 42。

**偏差与踩坑。**

1. **设计预估错了一格**：以为 111 题是 79 可判 / 32 不可判，实际 78 / 33（新增 4 题是 3 可判 + 1 不可判）。基线分母跟着从 79 变 78。
2. **「不管」的断言位置**：写在「不管」后面无效，必须写「方向词」后面。这是本轮唯一「设计写了、实现才发现写法不对」的地方。
3. **①′ 是新增句式**：`把下行放一边` 没有否定词，N63 三条句式一条都接不住。
4. **文档错误**：HANDOFF 限制第 32 条说「`上行车不算` 不认」，实测认（返回 `down`），已改口。
5. **措辞仍有一处不精确**：排除式在 note/caveat 里统一说「下行不算」，不逐字复述「先不管」。语义不反转，但不是原话，已写进 §4 与限制第 33 条。
6. 行数：`direction_text.py` 102→**152**、`answer.py` 752→**772**、`policy.py` 118→**125**、`cases_direction.py` 121→**152**、`test_n64_exclusion_words.py` **172**、`examples/42_exclusion_words.py` **117**。无模块越线。

**不能说的话。** 不是「系统理解了先不管」（5 条正则 + 两张小词表）；不是「排除式都支持」（`下行扔一边去`、`下行就先那样吧` 不认）；不是「读不准会追问到底」（问一格，答了 `needs_choice` 拒收）；不是「不会误报」（方向词与语气词无关共现也会问）；不是「`上行车不算` 以前不认」（以前就认，是文档写错了）。

## N65 / D-80 把「文档说得准不准」变成测试

**起因不是新功能，是一次收尾自检。** N64 写完，我按惯例查了一遍文档，发现交接说明在说反话：

| 位置 | 原文 | 实测 |
|---|---|---|
| HANDOFF 限制清单（重排前第 32 条） | 「`上行车` 不认」 | 返回 `('down','exclude')`，认 |
| 同上 | 「`下行先不管`、`把下行放一边`、`不考虑下行方向` 不认」 | 前两个 N64 已认；第三个 N63 就认 |
| HANDOFF 限制清单（重排前第 33 条） | 「仍**不认** … `不考虑下行方向`（后者其实认）」 | 一句里既列进不认又承认认 |
| HANDOFF 第 7 节 | 35 条挤在 33 个号上（编号 3 出现三次） | 三处「见第 N 条」全部指错条目 |
| `docs/N63_DESIGN.md` §4 | 同一批误列（`上行车`、`不考虑下行方向`） | 同上 |

**关键是：2310 项测试全绿。** 没有任何一条测试会因为这些而红。文档是这套系统对外的主要接口，它说反话，测试再多也救不了。

**改法。** 新增 `tests/test_doc_counts.py`（10 项），只测能稳定复算的结构：

- README 的题库数 == `len(CASES)`；
- `check_all.ps1` 的 `$examples` == `examples/[0-9][0-9]_*.py`（漏一个示例等于没测）；
- N≥37 的每一轮都有 `docs/N##_DESIGN.md`、且 §7 已回填；
- N≥39 的每一轮在 `DEVELOPMENT_LOG` 有段；
- HANDOFF 的轮次 ⊆ ROADMAP；
- 限制清单编号 `1..N` 连续；
- 限制清单不出现「列进不认又注明其实认」这种自打脸写法。

**不测测试总数。** 那会自指：本次运行还没结束，junit 是上一次的。总数仍由 `check_all.ps1` 自报、人工同步，测试只设下界（README 声明的数 ≥ 实际 `def test_` 个数），防「抄一个更大的数」。

**第一次跑就红了两条，都是真问题。**

1. 编号连续那条立刻抓出 `1,2,3,3,3,4,…,33`——历史遗留。重排为 `1..36`，再把三处交叉引用同步（原 22→24、23→25、33→35）。
2. **检查器自己骗人**：`_limit_items` 第一版用 `^\d+\. \*\*` 抓条目，只抓到 32 条——第 1、2 条以 `~~` 开头、第 11 条不带粗体。漏了三行，反而让「编号连续」这条永远看不出缺号。改成 `^\d+\. (.+)$`。这条比第 1 条更值得记：**一个太窄的检查器，会给出「通过」的假象**。

**顺带两处收口**：`n63`/`n64` 自检脚本里 `total == 2278` / `== 2310` 改成 `>=`——历史记录不该变成当前断言，否则每加一轮都要回头改旧脚本。README 里没有「N 个示例」这句话，就不去断言它，只校验 `check_all` 与磁盘一致（那个约束才是真的）。

**实测。** 测试 2310→**2320**（+10），0 失败；题库 111 题、六指标全 1.0 **不动**（这轮零代码改动，`src/tfm` 一行未动）。

**不能说的话。** 不是「文档与实现已经保证一致」（只保证 10 项结构一致）；不是「所有历史轮次都有设计文档」（N6/N7/N36 没有）；不是「测试数自动同步」（总数仍人工写，只加了下界）；不是「限制清单现在完全准确」（它现在不再自相矛盾，但措辞精度仍可能落后于实现）。

## N66 / D-81 「之外」是只算，不是剔掉

**起点**：N65 之后按计划做「方向性说法覆盖表」。先写探针，把 76 条说法逐条实测，再决定改什么——这是 N62→N64 三轮踩坑换来的纪律（改词表前先看旧行为）。

**探针结果比预想的好，也比预想的坏**：76 条里 57 条已经认（`只算` 9 种、否定把字 5 种、处置式 5 种、排除动词 14 种、方向+尾巴 13 种、连词反例 4 条都正确地不认），但 11 条没认出（`除了下行`、`除去下行`、`把下行剔掉`、`下行不用算`、`下行不必算`、`下行不看了`、`下行就别算了`、`就按上行算`、`下行可以忽略`、`下行忽略掉`），还有 1 条**读反**：`上行之外不算` 是「上行以外的不算」= 只算上行，却被尾巴规则 `[上下]行[^，]{0,4}?不算` 读成「上行不算」= 剔掉上行。

**读反比没认出更坏**：没认出只是退回合并口径（把不超说成超，假违规，用户会质疑）；读反是该报的不报（用户说只算上行，系统把上行剔了，剩下 1 列车不会超）。76 条里只有这一条属于这一类，但它说明「词的顺序」比「词的有无」更危险。

**修法**：`X 之外`/`除 X 外` 先判成 `only=X`，然后把命中段**挖空**再跑排除式——不用负向断言，因为要防的是同一段字被两条规则重复解读。另外 ② 动词表补 `除了/除去`，③ 尾巴补处置与否定两族，`就按上行算` 单列一条。

**顺手撞出一个文档反转**：`除了下行`（排除下行）与 `除了下行外`（只算下行）只差一个字、方向相反，前者被 ② 认、后者被 `除 X 外` 认，两条必须都在测试里，少一条就会漏掉整类反向错误。

**结果**：72 条说法 13 族全一致；题库 111→115（82 / 33），六指标 1.0，字面基线 0.5256→0.5488（45/82），坏桩 0.7027→0.7130（82/115，四道新题都是 ENTAILED 被它蒙对）。加题后 16 项历史测试红——都是硬编码旧题数，按 N65 R5 把历史轮改成下界（`>=`），当前值只留在 `test_verifiable_bench.py` 与快照测试里。

**没做的**：`除了下行` 的歧义没解；裸「外」不认；两侧都提的复杂句没排期；`仅看下行` 落 `unbound` 的措辞留给 N67。

## N67 / D-82 归因错了，用户的下一步就会走错

**起点**：N66 收尾时留了个尾巴——`仅看下行` 解析对、过滤也对，但正文说「库里只登记了 T3 一条占用窗」。当时我以为只是「措辞不自然」，做探针把整段答复打出来才看清问题有多大。

**三处不合**：① 库里其实有 3 条窗，是过滤器剔掉了 2 条，说「库里只登记了」是把自己的动作说成数据缺失；② 上一句刚说「只把这方向的车拿来比」，下一句问「这个区段还有别的列车吗」，自相矛盾；③ 用户读完会去补上行——**补上行正是他要求剔除的东西**。

**所以这轮只改措辞**：`note` 说清三件事（是过滤造成的 / 只有一列所以峰值不适用 / 不是缺数据），追问贴方向。`verdict`、`codes`、槽位名一个字没动，policy 与 dialog 没碰。

**撞护栏**：加完函数 `answer.py` 804 行，`test_no_god_module` 当场红。没去压行数糊弄，把三个过滤函数一起拆成 `explain/filter_notes.py`（90 行），answer.py 回 741。这是第三次因加功能撞 800 行，三次拆出去的都是「只依赖 CheckResult + 几个工具函数」的纯逻辑。

**测试写错两次，两次都是用例设计错**：想测 exclude 的单列写了 `下行不算`（其实保留上行 2 列，走不到单列）；想测 both 写了 `只算下行，下行不算`（这两句指向相反，是 conflict 不是 both）。实现没错，是我对语义的记忆错了——测试只验证实际行为，这正是它的用处。

**结果**：题库 115→116（82 / 34），六指标 1.0，字面基线 0.5488 不变（新题不可判、不进基线分母），测试 2419→2428，示例 44 个。

**没做的**：0 列与 1 列的措辞仍各写一套；追问仍是开放式而非「是否只有一列」的是/否；gap 路径共用同一句但没逐字核对语义。

## N68 / D-83 「这个方向没车」和「我把你的车剔了」不是一回事

**起点**：N67 修完「只剩一列」，顺手留下一句没审的 0 列话术：「题面要求只算上行，但库里这个方向一条占用窗都没有；没有可比的东西时说「满足」是空真，不这么说」。

**三处不合**：① 库里明明有 T3，是过滤器按方向剔掉的，答复连「剔了谁」都不提；② 用户说「下行不算」，回过来变成「题面要求只算上行」，把话改了；③「空真」是逻辑学词汇，用户要的是「到底超没超」。

**探针揪出一个更硬的**：0 列的追问问在 `occupancy` 上，而这一格属 `NEEDS_LIBRARY`——`dialog.py` 写明「占用窗是事实库条目，改它等于改数据源，不是补一句话」。实测用户答「上行没有车」或「T5 占用 [8,9)」，`converse` 一律停在 `clarify`、`turn.action=None`，**既不前进也不告诉用户为什么**。对比 1 列问在 `other_trains`（可补），答「没有别的车」直接 `ENTAILED`。

**改法**：把「0 列」拆成三种来源——库里有车被剔 / 题面写的窗被剔空 / 库里真没有（走 `unbound`）——各说一套；列出被剔车次；说「既不能说超了，也不能说没超」；追问末尾明写「这一格只能改数据源，补一句话不会生效」，不再假装能补。码、槽位名、`policy` 全不动。

**一条历史断言**：`test_n67` 里钉着「一条占用窗都没有」，这轮必然红。按 N65 R5 改成只钉码，文本断言只留一处。同一条话术写两份断言，早晚有一份跟不上。

**结果**：测试 2428→2443（新增 15 项全过），题库仍 116，示例 45 个。

**没做的**：0 列的闭环仍断着——`occupancy` 补不了，这轮只让用户知道为什么卡住；1 列追问仍是开放式；`X之外` 族仍只 6 条。

## N69 / D-84 一颗裸「有」把「只有」读成了肯定

**起点**：N67 让系统在只剩一列时问「除了 T3，下行还有别的车吗」。这轮去测「用户会怎么答」。

**探针结果**：46 条否定说法里 19 条被拒收。最刺眼的是「只有 T3」「只有这一辆」「就这些」「全在这了」「唯一的」——全是「没有别的车」，系统却答「不是『有』也不是『没有』」。

**根因（E3 代码阅读 + E2 实测）**：`_YES_RE` 里那颗裸「有」单独就能匹配。判定写的是
`if _NO_RE.search(text) and not _YES_RE.search(text.replace("没有", ""))` ——那个 `replace` 只挡住了「没有」里的「有」，挡不住「只有」里的「有」。于是否定词和肯定词同时命中，两个分支都不进，落到 `no_yes_no` 拒收。这跟 N66 修的读反是同一族：**否定句里藏着一个肯定字**。

**改法**：五段判定，顺序不能换——①「不止/不仅/不只」含「不」却是肯定，必须最先；②「只有/就/仅/唯一/就这些」必须在 `_YES_RE` 之前；③普通否定；④「不是/不多」；⑤整句表态（`^对|嗯|好|行|可以|是$`，`对不上` 不能被读成「对」）。另加中文数字「两列」「三趟」。

**刻意不修的**：`不` 单字仍然拒收（N46 的边界）；「不确定」「看情况」「不敢说」仍拒收。把「不确定」读成「没有」会让系统凭空少算一列车，比拒收危险。

**表是生成的**：81 条声明放在 `bench/answer_phrases.py`，生成脚本产出对照文档，测试用 `parametrize` 一条一个用例断言「声明==实测」。测试数因此从 2443 跳到 2538。

**结果**：81 条 8 族，0 条不一致；全量 2538 项 0 失败；示例 46 个。

**没做的**：「不仅没有」仍会读成肯定；「T5 [7,8)」拼句顺序反；中文数字只到「十」；`capacity` / `min_gap` 没有答语表。

## N70 / D-85 「你改数据源吧」等于没说

**起点**：N68 把 0 列的话说清楚了，末句是「这一格只能改数据源，补一句话不会生效」。话是对的，可用户被问了却答不上来——这不算修好。

**发现**：这套系统里早有改库通道。N59 给 `direction` 开了补事实路径，N61 用会话叠加层保证「第二次补的时候第一格还在」。探针一测：在叠加层里 `add` 一条 `Occupancy(T5, Section_BC, 8, 9)` 加一条 `Travels(T5, ..., "up")`，判定立刻从 `direction_filter_empty` 变成「只剩一列」；再补一条就成了 `ENTAILED`。**链路、叠加层、重判全都有，只差一个解析入口。**

**改动**：`occupancy` 从 `NEEDS_LIBRARY` 移到 `SUPPLIABLE_FACT`；`_supply_fact` 改成按名字分派，尾部「重判 + 记账」抽成 `_finish_supply` 两条通道共用；`empty_filter` 的槽位带上 `want`。

**唯一需要判断的地方**：用户在被问「这个方向有没有车」时给出的窗，算不算这个方向？我判断算。不记方向的话，下一轮又问方向，等于白答一次。这个判断写进了 `caveats`，用户看得见依据。

**为什么只认 `[起,止)`**：`Occupancy/4` 只有两个数、没有开闭位。`[8,9]` 含 9 点、`[8,9)` 不含，差一个点就可能把「刚好接上」判成「重叠」。所以闭区间一律拒收。要支持得给谓词加元数，牵动整个 `bench`，不能顺手做。

**两处历史断言改了**：`test_n59` 断言「occupancy 不能补」、`test_n68` 断言「只能改数据源」。这两条在原轮次都是诚实的，N70 之后变成假话。改的时候在测试里写清了原因——不是「测试跟着代码改」，是行为契约变了。

**结果**：测试 2538→2556（新增 18 项全过），示例 47 个，全量 0 失败。

**没通的**：闭区间不支持；`window_fix` 仍只能改数据源（它要一批窗，不是一条）；补进来的事实只活在会话里，不写回文件。

## N71 / D-86 库空那一格：从前到后都不是「支持一批输入」的问题

**起点**：N70 的末句是「`window_fix` 仍只能改数据源——它要的是一批窗，语义不同」。这句话本身没错，但把它当成本轮的任务描述就错了。探针先跑，结论和预期不一样。

**探针实测**（库里有方向、没有窗）：

| 用户答 | 结果 | `supplied_facts` | `caveats` |
|---|---|---|---|
| `T1 占用 [0,5)` | 还是问同一格 | 空 | 三句通用话 |
| `T1 [0,5)` | 还是问同一格，题面被改成「BC 区段 占用 T1 [0,5)」 | 空 | 同上 |
| `[0,5)` | 还是问同一格，题面被改成「BC 区段 占用 [0,5)」 | 空 | 同上 |
| `T1 占用 [0,5)，T2 占用 [3,8)` | **判出来了** ENTAILED | 空 | 空 |

第四行是关键：**一次给多条本来就能过**。两条窗粘进题面，题面自己凑够一对，检查层退回文本路径就判了。所以这一格从来不缺"支持批量"的能力，缺的是"知道自己在用哪份证据"——判定依据从库换到了题面，一个字都没记。

**改动**：槽位加 `source`（库空那处标 `library`，其余按 target 兜底判）；`window_fix` 在库空且 `store` 存在时走补事实通道——一次 1..8 条，全部合法才注入，同车两遍拒收，**不改题面**，`caveats` 写清只在会话；窗语法抽成 `winparse.py` 与 `occupancy` 共用，`supply_windows` 落 `win_supply.py`（`dialog.py` 816→774，守住 800）。

**两个不在计划里的发现**：

1. `_merge_window` 之后重判用的是 `self.store` 而不是 `_store_now()`，**叠加层会被丢掉**。N59 引入叠加层时就埋下了，只是一直没有一条路径同时用到「补事实」和「补句子」。这一轮正好踩中：补第一条窗 → 回答"还有别的车吗" → 第二次重判看不见刚补的窗 → 又回到"请给窗"。改一行，闭环才真的闭上。
2. 「还有别的车吗」的回答里带一条窗，原来被当成"有"，然后再问一次窗——用户已经给了数据，系统当没看见。现在只要 `store` 在、回答里认得出窗，就走同一条补事实通道。

**为什么没改 `test_n48` 的旧断言**：它断言"没有数据源时，两条窗分两轮补进来仍判 CONFLICT"。判断是旧行为对——`store is None` 时没有任何数据源，用户的话就是唯一证据，那就该记进题面。所以分派条件加了 `self.store is not None`，旧测试一个字没动。

**结果**：测试 2556→2580（新增 24 项全过），示例 48 个，全量 0 失败。

**没通的**：同车两段重叠仍只能改数据源（要撤旧加新）；批内两条窗互相重叠不检查；**库与题面两个证据源的优先关系仍未定**——库里有窗时 `_kb_check` 不看题面，两地分置既不合并也不报错，只说"判不了"。这一条比 `window_fix` 本身更根本。

## N72 / D-87 把"存的信息"摆出来，并把表搬到云上

**起点**：连续 71 轮都在改判定行为，但"这套系统到底存了什么"只有翻源码才知道。用户要的是两件事：一个能看的知识界面，和一套"终端不预训练、联网取表"的用法。

**先认清存的是什么**：不是权重，是四张纯文本表——条款库 53 条（每条带标准原文与行号）、谓词对齐台账 17 条、可验证题库 116 题、冻结样本 90 条。加起来不到 200 KB。这个体量决定了架构：**"联网取知识"本质是下载 + 校验，不是推理**。

**做法**：

1. `tools/export_web.py` 把四张表导出成 `web/data/*.json`，附 `manifest.json`（逐份 bytes / 行数 / sha256），再把数据内联进 `tools/web_template.html` 生成单文件 `web/index.html`。单文件是刻意的：数据内联后双击 `file://` 也能开，不受 fetch 跨域限制。
2. 界面六页签：概览（KPI + 分族条形 + 六指标 + 冻结指纹）、条款库、谓词与对齐、题库（按族/结论筛选 + 展开看事实与判据）、样本集、云端架构（含 42 条自曝边界）。
3. `client/tfm_client.py`：纯标准库薄客户端。拉表 → 用 manifest 校验 sha256 → 检索；`ask` 交给本地 `tfm`（无权重，秒级），没有 `tfm` 时明确说"静态托管不具备推理能力"，不假装能答。

**两个坑（都会静默出错）**：

1. `Path.write_text` 在 Windows 会把 `\n` 翻成 `\r\n`，于是"算哈希的字符串"和"落盘的字节"不是同一个东西——`verify` 一跑五份全红。改 `write_bytes` 后五份全绿。这类错误不会抛异常，只会让校验永远失败。
2. `by_family` 里只有 `n_answerable` / `n_unanswerable`，没有总数，界面条形图全显示 0。导出时补 `n`，而不是在 JS 里猜字段名。

**一处顺手的修正**：谓词视图原来只从条款库聚合，结果 13 个"标准无对应"的本地扩展（含 `Occupancy`）在界面上根本不出现——恰恰是最该被看见的部分。现在合并 alignment 台账，标 `origin: local` 并写"标准里没有，属本地自造，需在论文里单列"。

**结果**：测试仍 2580（未改判定逻辑）、示例仍 48 个；`web/data` 6 个文件 192 KB，`index.html` 190.9 KB；`verify` 五份全绿；六个页签零 JS 报错；筛选用例实测（`容量` → 63 题、`absent` → 12 条）。

**没做的**：GitHub 上传没做——本机没有 `gh`、也没有远端仓库地址与凭证，`web/DEPLOY.md` 给了三步命令。Pages 不做推理，要"服务端判定"得自己起函数服务。


## N73 / D-88 听懂同一种意思的别的说法，但不许因此判错

**起点**：N72 把表搬上了网，可**问法只有一种**。用户拿真人话去问，系统并不"听不懂"，而是"听不出"
——两者在正文里长得一样，都是「谓词或句式未实现」。这句话把责任推给用户：你自己猜该怎么改。

**先测再改**（经验条 `retrieval-lexicon-regression-guard` 的硬要求）：`tools/probe_paraphrase.py` 写 24 条真实人话，先存基线 `outputs/nlu_baseline.json`。
基线：11 条落 `refuse / signature`，只有 2 条能 explain。三类典型失败：区段只说 `B到C`（没写 `BC`）、`T1 跑 90`（没写"速度记为"）、
`两趟车起码要隔 3 分钟`（没写"最小间隔为 3"）。

**判断（D-88）：只做归一，不做推理。** 新增 `tfm.nlu` 一层，职责只有"把话读成槽位 → 拼回一句规范句 → 交原管线重判"。
三条硬约束：不猜值（读不出就是 `kind="none"`）、不改判定（归一层没有判定函数）、不归一"读不准"的话。

**为什么不是直接判**：直接判要把峰值比较、单位换算、阈值口径复制一遍，两份逻辑迟早分叉——N31 的 `vague`、N39 的单位、N42 的转述保真都栽在这个模式上。
归一 + 重判的好处是：归一层只可能**读错**，不可能**判错**；读错会被 116 题全量立刻抓到。

**插入点**：`explain/answer.py` 的 `answer` 改名 `_answer_once`，新包装 `answer(..., paraphrase=True)`：
先跑一遍，只有 `action != "explain"` 才进 `nlu.retry`，`retry` 通过回调重跑（不 import `answer`，不循环依赖）。

**第一次跑全量就红了：`refusal_accuracy` 1.0 → 0.6471（12 题回归）。** 四个原因，每个都变成一道闸：

1. **模糊阈值被拍成准数**：`3 左右` / `3 到 5` / `3 余` 抽成 `3`，3 道题由拒判变 `ENTAILED`。
   → `read()` 直接复用 `check.segments` 的 `cap_vague` / `gap_vague`，`vague=True` 即 `usable=False`。
2. **方向口径被抹平**：`按方向计` / `不按方向计` / `不能不按方向` / `只算上行，不把上行算进来` / `先不管那些车`
   被改写成一个规范句，6 道 `dir-*` 题由拒判变能判。→ `_DIRECTION_TOUCH` 命中任一方向词即 `direction_sensitive`。
3. **单位被凭空补上**：`T1 速度记为 30` 被写成 `30 km/h`，`cal-01`/`cal-06` 由拒判变能判。→ 新增 `limit_unit`，单位没写就不写。
4. **时刻与坏窗被吞**：`…，15 时是否超容量？` 归一后丢掉时刻；`[0,0)`、`[20,10)` 被 `hi>lo` 过滤掉、把"该报的错"变成"没窗"。
   → `has_time` / `broken_window` 都令 `usable=False`。

另修两处：`Answer.slots` 与 `detail["missing"]` 是两条路各写的，`_slots_of_answer()` 合并两者；
`canonical()` 必须带 `共 N 列车`，否则 `test_n47 TrainCount` 里"只见 2 条窗却 entail"回归。

**一个容易写坏的边界**：把**所有**拒答都当"没读懂"去改写。拒答有两种——`codes` 含 `signature`（真没读懂，可以改写），
和不含（如「T1 红灯，**不必**停车」，读懂了但否定不能按字面译，**一个字不动**）。写错这一条，等于把系统的判断力说小了。

**结果**（24 条探针）：13 条改善——6 条拒答→可判（`上限 2 列的 B—C 段…装得下吗`→`ENTAILED`）、
3 条追问→可判（`BC 段限速 80，T1 跑 90`→`REFUTED` 差值 10）、4 条拒答→"知道你在问什么、还差 N 项"+可照抄的问法；
1 条给范围说明（`会不会晚点` → "本系统只判四类…"）；10 条不变（含乱码与"有理由的拒答"）。

**回归**：题库 116 题六个指标仍全 1.0 / 0.0，`n_suppliable=11`；`test_已给结论的题一个字都不变` 逐题比 `text` 与 `verdict`。
测试 2580→2606（新增 26 个），示例 48→49（`49_paraphrase.py`，已进 `check_all.ps1` 清单）。

**没做的**：`paraphrase` 族还没进题库——"这些说法该不该算应判"是另一个问题，扩进去会牵动快照 hash 与十几处文档数字；
`canonical()` 只有容量/间隔/超速三种句式，新题类要另写模板。

**这一轮真正的产出**：把"读不懂"和"读不准"分开了。读不懂 → 说清在问什么、缺哪几格、可以照怎么说；
读不准 → 明确不改写，并说清为什么不能改写。在此之前，这两件事在用户眼里是同一句话。

## N74 应答模式层与术语表（D-89）

**问题**：用户输入「交通是什么」，系统回「这句我没读准，不敢按默认口径答……本系统只判四类」，
动作 `refuse`、结论 `NOT_APPLICABLE`、码 `signature`。

这句话技术上没错，但它把**设计边界**说成了**能力缺口**：用户听到的是"它不认识这个词"，
而真相是"它只有一条出口，所有句子都被迫走『读成题目→判定』"。

**判断**：这不是补词表能解决的问题。定义类问题永远读不成题目——它缺的不是槽位，是出口。
所以这轮不扩词表，加一层**模式路由**。

**做法**：

1. `src/tfm/modes/terms.py`：加载 `data/terms/terms.jsonl`，只做全等（术语名 / 别名）与后缀最长匹配，
   **不做子串模糊匹配**——否则「列车晚点」会被「列车」吃掉。
2. `src/tfm/modes/router.py`：`looks_definitional()`。句子里有数字或 `[` 立即判否，把判定题留在原路；
   有 cue（是什么意思 / 什么是 / 什么叫 / 指的是 / 有什么区别……最长匹配）或者在表里整句命中才算释义。
   `_NUM` 只含 `\d` 与 `[`，**不能**加「占用」——加了之后「占用窗是什么」会被自己挡掉。
3. `src/tfm/modes/define.py`：正文与等级。A 级念出「出处：ITS 0293.1 6.2（第 500 行）」+「原句：「…」」；
   P 级念出「来源：项目定义（本系统）〔不是标准条文〕」；未收录 → `refuse` + `grade=D` + 报库的构成与相近术语。
4. `src/tfm/explain/answer.py`：`answer()` 最前面分流；`Answer` 加 `mode` / `grade` 两个带默认值的字段（位置参数顺序不变）。
5. `src/tfm/llm/contract.py`：`SCHEMA_VERSION = "1.2"`，`ask_json()` 带 `mode` / `grade`，新增三条 caveat。
6. `data/terms/terms.jsonl`：49 条 = 42 条标准条款（第 6.1–6.4 与附录 B，逐字对齐 `bench/standards/its0293_1_rail.jsonl`）
   + 7 条项目定义（交通 / 容量 / 最小间隔 / 超速 / 占用窗 / 口径 / TSRL）。两条刻意写法：
   「容量」注明与「列车容量」不是同一个量；「占用窗」注明 `Occupancy/4` 无开闭位，故闭区间一律拒收。

**实测**：`交通是什么` → P 级，含「不是标准条文」；`什么是列车` → A 级，出处 6.2 / 第 500 行 / 原句；
`乘客和旅客有什么区别` → 「是同一条术语，旅客是别名」；`容量和列车容量有什么区别` → 两条定义 + 一句辨析；
`不粘锅是什么` → D 级 + 49 条构成 + 相近术语；`列车晚点` → **不被劫走**；
`BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗` → `mode=None`、`ENTAILED`。

**回归**：116 题六指标仍全 1.0 / 0.0，`n_suppliable=11`；判定题 `mode` 恒 `None`。
契约升版导致两处写死 `"1.1"` 的断言失败（`test_llm_contract`、`test_serve`），按规矩改断言并注明原因。
测试 2606→2624（新增 18 个），示例 49→50（`50_ask_modes.py`，已进 `check_all.ps1` 清单）。

**顺带**：网页加「术语表」页签（`tools/export_web.py` 导出 `web/data/terms.json`，模板加 `viewTerms()`），
49 条可搜、A 级显示条款号与行号、P 级显示「项目定义」。界面因此第一次能"翻到"它的定义来源。

**没做的**：M4 估计 / M5 方案（V3 文档里排 N75–N79）；术语表只覆盖铁路部分标准，
要覆盖交通全域需引入公路 / 城市交通 / 民航的权威来源，来源清单待定。

**这一轮真正的产出**：把「我不想答」和「我没有」分开了。
在此之前，一个定义问题和一个超纲问题，在用户眼里是同一句话。

## N75 数值答案的「可复算卡」（D-90）

**问题**：数值题的正文已经写着「独立复算：2/2 项通过」，但那是给人看的一句话。上游大模型拿到它只能复述，
没法回答三个必然会被问到的事：用了哪几个数、怎么算的、我不信我怎么自己跑一遍。

**做法**：新增 `src/tfm/numeric/card.py`。它**不重算、不改写、不加新字段**——卡里的每个数字都出自
`solve()` 落盘的那份 proof，校验项直接搬 `verify()` 的结果：

```
任务：通行能力与需求比较   输入：{"capacity": 1800.0, "demand": 1950.0}
公式：差额 = 需求 − 能力；差额 > 0 记「不成立」，否则记「成立」并给余量
校验：2/2 项通过  [OK] 状态与差值同号  [OK] 超出量可重算
复跑：python -m tfm.numeric.card "某区段通行能力 1800 veh/h，需求 1950 veh/h。超出多少？"
```

数值答案改标 `mode="compute"`、`grade="B"`，卡挂在 `detail.compute`；契约 1.2→1.3 新增 `compute`。

**一个必须守住的细节**：`verify()` 对「确实缺参数」也会返回全过（它核的是"拒答有没有列清"）。
如果直接用 `all(c.ok)` 定等级，缺参数的题会被标成 B——等于把「我不知道」说成「我算准了」。
所以加了 `_is_recomputable()`：`none` / `under_specified` / `NOT_APPLICABLE` 一律 D。

**顺带**：加完后 `answer.py` 到了 803 行，撞上架构测试的 800 行护栏。把数值拼装整体搬到
`explain/numeric_route.py`（拆的是拼装，不是算术），`answer.py` 回到 649 行。

## N76 能力自述（D-91）

**问题**：用户问「你能干什么」，以前只能得到一句「本系统只判四类」。这句既没告诉他怎么开口，
也没告诉他不会的事该找谁。

**做法**：`src/tfm/modes/capability.py` 把三类能力连同**怎么问**与**凭什么**一起列出，再单独列
「我不会的」四条（预测 / 优化 / 实时 / 闲聊）并各给一句转交建议。数字全部运行时取自代码：
题库题数、族名来自 `bench.verifiable.CASES`，术语条数来自 `modes.terms.load()`。
它能自证诚实，因为**它没有自己的知识，只有对自身配置的转述**。

路由顺序：释义 → 自述 →（落到）判定/计算。理由是「什么是列车」这类句子里也可能出现能力词，释义更具体应优先。
带数字的句子一律不进自述（那是问题目）。

**网页**：使用指南顶部直接渲染这段文字，由 `tools/export_web.py` 现场生成 —— 手写一段"能力介绍"必然会与实现脱节。

**回归**：116 题六指标仍全 1.0 / 0.0；判定题 `mode` 仍为 `None`。
测试 2624→2639（新增 15 个），示例 50→51（`51_compute_capability.py`）。

## N77 转交模式（D-92）

**问题**：拒答的信息量是零。「明天早高峰会不会堵」得到「我只判四类」，用户知道我不能答，
但不知道缺什么、该去哪儿要、换个问法行不行。

**做法**：`src/tfm/modes/handoff.py`，四族 `prediction` / `optimization` / `realtime` / `chitchat`。
每族五个字段：`need`（缺什么，字段级）、`from_where`（这类数据通常在哪个环节产生）、
`why_not`（为什么不是我"不肯答"）、`instead`（同一件事里我能答的那一小块，例句必须跑得通）。

**两个判据**：
1. cue **按首次出现位置**取优先。「怎么优化，明天会不会堵」→ 优化；反过来 → 预测。
   不按字典序、不按族顺序——那会随代码改动漂移。
2. 带数字或 `[` 一律不进转交。`T1 [0,8) 会不会晚点` 已经给了对象，归原管线说缺什么。

**回述**：正文第一行把用户的词念回去（「会不会晚点」这件事我不做……），并保留
「本系统只判四类」口径行——`tests/test_n73_paraphrase.py` 就靠这句，删了会红。

**契约** 1.3 → 1.4，新增 `handoff`（`kind/kind_cn/need/from_where/why_not/instead/cue`），
非转交恒 `null`。`caveats` 加「这是转交，不是能力评价……不代表别处一定能解」——
少了这句，上游会把"我不做"复述成"做不到"。

**红线**：不写"某系统可以解决"（替别人打包票），不把"我没有数据"说成"问题无解"，
`instead` 不写安慰话。测试用词表扫描 `保证 / 一定能 / 肯定能 / 必然解决 / 包解决`。

## N78 术语扩源（D-93）

扩到 56 条（42 标准 + 14 项目定义）。新增 7 条：余量 / 需求 / 开闭区间 / 方向口径 /
晚点 / 拥堵 / 转交。**一条 A 级也没加**——本地没有公路、城市交通、民航的原文语料，
编一条就是假 A 级。

「晚点」「拥堵」是负条目：进表不是为了答，是为了被问到时立刻说清"本系统不判 + 为什么"。

**一次否决**：初版还加了「区段」，跑出来却是 A 级「线路段」——因为 `线路段` 早有别名 `区段`。
同一个词挂在两个条目上，查找顺序一变等级就从 P 跳到 A。删掉该条，并加 `test_别名不撞车`。

## N79 计算题型扩容（D-94）

从"判是否"到"算多少"：`travel_time`（距离÷速度→分钟）、`speed_from_time`（距离÷用时→km/h）、
`headway_capacity`（⌊1h÷间隔⌋→列/h），题型 5→8，卡片表 9 项。

**没有单位就不算**：`距离 120，速度 80` 一律 `task=none`——120 可能是米也可能是公里，差 1000 倍。

**抢答**：`headway_capacity` 只认「一小时能 / 每小时能 / 一小时最多 / 每小时最多 / 一小时可以开」，
不认光秃秃的"间隔 3 分钟"，否则会把「最小间隔 3 分钟，BC 段是否满足间隔」这种判定题吃掉。

**复算三条独立路径**：速度×时间回距离（容差 `max(1e-3, d×1e-6)`）、`kmh×hours×1000` 回米、
取整后双边夹逼。`×1000` 首版漏了，正是这条校验自己抓出来的。

**回归**：116 题六指标仍全 1.0 / 0.0。
测试 2639→2690（新增 51 个），示例 51→52（`52_handoff_calc_terms.py`）。

## N80 元信息模式（D-95）：问「系统自己」不许答「我没读准」

**修改原因**：12 人模拟试用（4 类人群 × 3 人 × 3 问）36 问里，11 问被回同一句兜底
「这句我没读准，不敢按默认口径答」。逐条看，8 问问的是系统自己——条款出处 / 契约字段 /
怎么调用 / 数据哪来 / 多少条 / 能不能私有化。答案系统本来就知道（都在仓库文件里），
缺的是出口：此前只有释义 / 自述 / 转交 / 判定 / 计算五个出口，问"你自己"的话全掉进兜底。
兜底那句还把责任推给用户的表达——用户被这么说两次就不会再问第三次。

**修改内容**：`src/tfm/modes/meta.py`（新）六类 + 三特例：`clause_of_pred` / `schema` / `api` /
`corpus` / `scale` / `deploy` / `alignment` / `overlap_rule` / `not_judged`。`mode=meta`、`grade=P`。
路由插在转交之后、原管线之前（`explain/answer.py`），并保留"带数字或 `[` 不进"的护栏。
三条硬规则：数字现场数、说过的话可自查、元信息不许抢题。
`modes/__init__.py` 导出 `answer_meta/looks_meta`；`modes/__init__.py` 文档里的模块表同步。
顺带补 3 处转交漏词：`optimization` 加 方案比选/比选/多方案/做方案；`chitchat` 加 能替代/会取代/取代调度员/替代调度；
`prediction` 加 什么时候晚点/啥时候晚点/何时晚点/什么时候会堵。
另修两处 UI 措辞（试用时用真实终端敲出来的）：`define.py` 正文去掉重复的 7 处「答：」前缀；
`contract.py` 的 `caveats_of` 在 `mode=handoff` 时不再追加「已拒答：缺证据或缺权限」——
把"我没有这个能力"说成"你权限不够"是错的。

**影响模块**：`modes/meta.py`、`modes/__init__.py`、`modes/handoff.py`、`modes/define.py`、
`llm/contract.py`、`explain/answer.py`。契约字段不变（仍是 1.4，只多一个 `mode` 取值）。

**测试结果**：全量 `pytest` 0 失败 0 错误；新增 `tests/test_n80n81.py`（30 项）。
试用复跑：兜底 11 → 0。示例 52→53（`53_meta_overlap_trial.py`）。
文档：`docs/N80_DESIGN.md`、`docs/TRIAL_12_USERS.md`。

**是否影响接口**：不影响。字段集合不变；`mode` 多一个取值 `meta`，`detail.meta.kind` 是新增的可选子字段。

## N81 区间重叠题型（D-96）：可判定的题不该拒答

**修改原因**：试用里数学系学生问「T1 [0,8) 和 T2 [8,10) 会不会被判成重叠」，
计算机教师问「同一列车两段窗重叠了会怎样」，两句都落兜底。可前者有唯一答案：
左闭右开下两段只在 8 相接，而 8 不属于前者 → 不重叠。

**修改内容**：`numeric/tasks.py` 新增 `_p_interval_overlap`（第 9 个题型）+ `_INTERVAL_RE`。
判定 `max(起) < min(止)`；端点相接再看闭合（两端都含该点 = 长度 0 的重叠）。窗写反 → 拒判。
复算是**独立第二条路径**：0.5 步长采样问"有没有点同时落在两段里"，再与 `min(止)−max(起)` 对账。
`numeric/card.py` 补 `TASK_CN/FORMULA`；`explain/render.py` 补四个题型中文名
（`travel_time / speed_from_time / headway_capacity / interval_overlap`），
不再让用户看到 `任务：travel_time` 这种代码标识符。
术语表 56→57 加「重叠」（`tools/extend_terms_n81.py`，带别名撞车检查）；
`pred` 置空——`Occupancy` 不是标准谓词，不能挂上去充数（被 `test_谓词名与对齐台账一致` 当场拦下）。
「同一列车两段窗重叠了会怎样」归 N80 的 `overlap_rule`（同车 CONFLICT / 异车进容量 / 端点相接不算）。

**影响模块**：`numeric/tasks.py`、`numeric/card.py`、`explain/render.py`、`data/terms/terms.jsonl`、
`tools/extend_terms_n81.py`。契约字段不变。

**测试结果**：全量 `pytest` 0 失败 0 错误；`test_n80n81.py` 里 6 项专钉重叠（含端点闭合、写反、复算、卡片等级）。

**是否影响接口**：不影响。`detail.compute.task` 多一个取值 `interval_overlap`。

## N82 追问承接（D-97）：第二句只说「为什么 / 再加一段 / 改容量」也要接得上

**修改原因**：12 人试用是 36 个一次性完整句，真实对话不长这样。实测：
第一句答住以后，`为什么` / `再加 T3 [10,12) 呢` / `容量改成 1` / `那 XY 段呢` 四句全落兜底。
每句都缺东西，而缺的东西就在上一句里——让用户为迁就系统把题面重打一遍，是设计问题不是用户问题。

**修改内容**：新增 `src/tfm/nlu/followup.py`。只做一件事：拿上一轮的**规范句**
（`detail.nlu.canonical`）做定点改写，补完交回**同一条管线**——所以「承接出来的句子」
与「用户自己重打一遍」走同一段代码。五类动作：`why`（不重判，复述依据与结论）、
`add_window`、`drop_window`、`set_capacity`/`set_gap`、`set_section`。每次只改一格，
其余照抄，正文印「按上一问补成：…」，用户可核。
三条边界：补不出来就不补（两段窗全删光 → 明说至少留一段）、跨题型不硬接
（间隔题后的「容量改成 1」是换话题）、换话题就断开（`进路是什么` 不当承接）。

**过程中撞上的真问题**：规范句再喂回 `answer()` 时 `detail.nlu` 不再出现（它本来就是这个形状），
`remember()` 拿不到 `canonical` → 上下文只活一跳：`再加` 接住了，`容量改成 1` 又落回 `clarify`。
加 `adopt(prev, plan, ans, question)`，用刚印给用户的那句话当规范句接力——这也是可核对的，
于是顺手把它变成判据：`test_承接等于重打` 要求补全句能独立跑出同一结论。

**影响模块**：`nlu/followup.py`（新）、`tools/ask.py`（`show` 返回可承接的一轮、`_handle` 分派）。
契约不变——承接发生在交互层，HTTP / `ask_json` 仍无状态，不做多轮。
计算题（行程时间 / 重叠）没有规范句，一律不接。

**测试结果**：全量 2742 项 0 失败 0 错误；`test_n82.py` 22 项，含「承接 = 重打」
与「补全之后结论确实会变」两条判据；`examples/54_followup_chat.py` 跑三段真实对话。

**是否影响接口**：不影响。新增 `remember` / `adopt` / `plan` / `why_text` 四个函数，`Answer` 结构未动。

**补丁（同日自检发现）**：交互模式里第一句就打「为什么」，系统原来回「这句我没读准」——
可它读得很准，缺的是上一句。新增 `orphan` 分支：说清"这类话要接着上一句才成立"，
并给一句可直接照抄的完整问法。`ask.py` 单次问答也走同一条路（`_handle`），
不再出现"问你一句、答我一句我没读准"。测试 2742→2754（`TestOrphan` 8 项）。

## N83 真机终端试用（D-98）：系统问「缺一格」，用户下一句补上——要接住

**修改原因**：12 人试用第 4 轮按用户要求改成**真机操作**（Windows Terminal → run.ps1 交互模式，逐人敲 36 问 + 追问）。
36 问结论与脚本一致，但「企-1 铁路局调度工程师」的第二句暴露出对话断线：
系统问「该区段上一列车的占用起止时刻（写成 T1 占用 [起,止)）」，用户照答 `T1 占用 [0,8)，T2 占用 [3,11)`，
系统回「列车或区段指代不明」——底层 `ClarifySession.supply()` 早就有（N59/N71），断的是 `tools/ask.py` 这一层：
每行都当新问题重新 `ask_json`，没挂 clarify 会话（脚本直接调 `answer()` 测不到）。

**修改内容**：`tools/ask.py` 交互状态从 `last` 扩成 `last + sess`。clarify 时挂 `ClarifySession`（`ask()` 一次留下槽位），
下一行先 `supply()`：收敛则打印并结束会话；仍 clarify 继续挂着；`SupplyRejected` 打 `〔没收〕<hint>` 并说明「取消 / 直接问新问题」，
连拒两次自动退回新问题（不卡人）；`取消` 丢会话。补格收敛后 `followup.recall()` 用 `nlu.utterance.read()` 读回规范句，
让「补窗 → 为什么」也接得上。顺手两处：转交新增 `boundary` 族「能力边界（能不能替代人）」，
「以后能替代调度员吗」不再说成主观评价/通用对话模型；加 `run.cmd`（新 PowerShell 直接 `.\run.ps1` 撞 Restricted 执行策略），
README 过期计数 2580 项 / 49 示例 → 2768 / 54。

**影响模块**：`tools/ask.py`、`src/tfm/nlu/followup.py`（+`recall`）、`src/tfm/modes/handoff.py`（+`boundary`）、`run.cmd`（新）、
`tests/test_n83.py`（新）、`tests/test_n80n81.py`（一条族名更新）、README。

**测试结果**：全量 2768 项 0 失败 0 错误；`test_n83.py` 12 项（走真实 CLI 重定向 stdin 的交互循环）。

**是否影响接口**：不影响。`Answer` 结构与契约 1.4 未动；新增的 `boundary` 是 `handoff.kind` 的一个新取值。

## N84 计算题承接与补参数（D-99）

**背景**：N83 汇报的遗留短板①——`followup` 只认判定题规范句，计算题后跟「换成 100 km/h 呢」落兜底；
计算题缺参数时 clarify 缺项在 `compute.inputs.missing`（`clarify` 为 `[]`），挂空 `ClarifySession` 后 `supply()` 抛 ValueError。

**改动**：
- `src/tfm/nlu/followup.py`：`Turn` 加 `task`、`is_compute`、`labels`；`remember()` 无规范句时走 `_compute_turn()`；
  `plan()` 走 `_plan_compute()`——按任务换一格（travel_time: 距离/速度；speed_from_time: 距离/用时；
  headway_capacity: 最小间隔；capacity_demand: 通行能力/需求；interval_overlap: 带车次的窗），
  定点替换后交回 `ask_json`；换不了给 `compute_unsupported` 说明（不落兜底、不冒充判定）；
  `_is_rewrite_sentence()` 防完整新问题被误当改数；速度/距离/时间正则补中文单位并处理重叠。
- `src/tfm/numeric/tasks.py`：headway 复算容差 `max(1e-9,(n+1)*5.1e-7)`；中文速度单位；travel_time / speed_from_time 缺参补 `missing`。
- `src/tfm/nlu/need.py`（新）：`MissingNeed.from_response`，只收带单位的数（裸数拒收），拼回原问句末尾。
- `tools/ask.py`：clarify 时优先挂 `MissingNeed`，否则 `clarify` 非空才建 `ClarifySession`。
- `tests/test_n84.py`（新，34 项）；`tests/test_n82.py` 改 1 条（原「计算题不产生上下文」改为「缺参数产生的澄清不产生上下文」）。

**测试结果**：`test_n84.py` 34 项全过；与 N85/N86 一起全量 2842 passed / 0 failed。

**是否影响接口**：不影响契约；`compute.inputs.missing` 由空变为列出缺项。

## N85 JSONL 会话（D-100）

**背景**：N83 遗留短板②——`python -m tfm.serve` 一行一问无状态，补格与承接只在交互模式有效。

**改动**：
- `src/tfm/serve/session.py`（新）：`SessionStore`/`_Session`，`step()` 复刻交互顺序：pending 走 `supply()`
  （收敛→`recall`、再 clarify→更新、`SupplyRejected`→`〔没收〕`保留 pending、连拒 2 次退回新问题、取消→放弃）；
  last 走 `followup.plan()`（说明 `mode=followup`、why 复述、rewrite 重判并 `remember`）；否则新问题。
- `request.py`：可选 `session`（非空字符串或整数，bool 拒），错码 `bad_session`。
- `handler.py`：`handle(obj, sessions=None)` / `handle_line(raw, sessions=None)`；无 `session` 或没传 store 走原无状态路径。
- `cli.py`：`main` 建 `SessionStore` 传 `handle_line`；`__init__.py` 导出 `SessionStore`。
- `tests/test_n85.py`（新，22 项：协议、补格、追问、计算题补数、CLI 端到端）。

**测试结果**：`test_n85.py` 22 项全过（首跑一处断言写错「是否满足最小间隔」→ 改断合并后题面含窗；`need.py` 用时正则漏可选 `?` 致「2 小时」拒收已修）。

**是否影响接口**：请求加可选 `session`；带 `session` 的响应外层多 `session` 壳，`response` 15 字段原样；无 `session` 行逐字节不变。

## N86 术语表走出铁路（D-101）

**背景**：12 人真机复跑遗留短板④——术语表 57 条全是轨道口径。

**改动**：`tools/extend_terms_n86.py` 追加 10 条非铁路通用术语（信号周期 / 绿信比 / 饱和流率 / 服务水平 / 车头时距 / 交通量 / 交通密度 / 公共交通 / 多式联运 / 换乘），
全 P 级（`source.kind=project`），A 级恒 42 条；每条 `note` 写明本系统不判或边界；别名不撞车；
`tests/test_n86.py`（新，18 项）；重导 `web/data/*.json`（术语数 57→67）。

**测试结果**：`test_n86.py` 18 项全过（首跑 note 断言只认「不判/只判」，服务水平 note 写「不做」→ 断言放宽为三者之一）。

**是否影响接口**：不影响。

## N87 本机小接口 + 网页「问一句」多轮（D-102）

**背景**：N83–N86 汇报遗留「网页端无多轮」。翻模板发现网页原本只是数据浏览器（没有交互问答），
不能在 JS 里再写一份判定逻辑，于是做「页面只做前端、判定交给本机小接口」。

**改动**：
- `src/tfm/serve/http.py`（新）：`ThreadingHTTPServer` 子类；`GET /`（托管 `web/index.html`，`--no-page` 可关）、`GET /api/health`、
  `POST /api/ask`（`handle(text, sessions=store)`，一把锁串行进会话）、`OPTIONS`（CORS + `Access-Control-Allow-Private-Network`）；
  64 KB 上限，超了先读掉（≤4×上限）再回 413 `too_large`；客户端断开不刷栈；`make_server(host, port=0)` 供测试。
- `tools/web_template.html`：新页签「问一句」（`viewAsk`/`askSend`/`askPing`/`askLogHtml`/`askNewSession`/`ASK_EXAMPLES`）、CSS、
  `bind()` 事件、render 映射；「接着问」按钮（补窗 / `80 km/h` / `为什么`，后者看 `session.followable` 或 `trace` 的 `nlu:canonical=` / `numeric:`）；
  使用指南「三条上手路径」→「四条」、页签表加「问一句」。
- `src/tfm/serve/session.py`：`_envelope` 的 `session` 壳加 `followable: self.last is not None`。
- `web_ask.cmd`（新）+ 桌面快捷方式「基于TSRL大模型-网页问答」。
- `tests/test_n87.py`（新，19 项）；`web/index.html` 与 `web/data/*.json` 重导（`manifest` 指纹随之更新）。

**踩过的坑**：
- 413 直接回不读 body → 客户端收到的是连接重置；改为先读掉（有上限）再回 413。
- 真机浏览器里发现「补格收敛后」的响应 `trace` 没有 `nlu:canonical=`（合并句走 `supply()`），网页据此不提示「为什么」→ 会话壳加 `followable`。
- 带 `facts` 的容量题答完 `followable=false`（N82 起就没有规范句），网页不再错误提示「为什么」，硬问如实回「没有上一问」——写成测试钉死。
- `tab.click(索引)` 在内置浏览器点导航按钮报 Element BUTTON 错 → 用 `evaluate` 里 `querySelector('nav button[data-tab="ask"]').click()`。

**测试结果**：`test_n87.py` 19 项全过；真机浏览器实测三条流程（补格→为什么 / 计算换数 / 事实库容量题）符合预期；导出页 JS `node --check` 通过；全量 2861 passed / 0 failed（2842→2861）。

**是否影响接口**：`POST /api/ask` 与 JSONL 批处理同形；`session` 壳新增 `followable`（加法，不改旧字段）。

## N88（D-103）第 5 轮 16 人真机复跑 + 六处修补（2026-12-20）

**背景**：N84–N87 之后没有按人群复验过。按 3 教师 / 3 相关学生 / 3 无关人士 / 3 企业 / 4 其他（开发者、中学教师、留学生、公众号作者）共 16 位模拟用户，在真机桌面实际使用：内置浏览器开 `http://127.0.0.1:8765/` 的「问一句」14 人（56 问）、Windows 终端 `.\run.cmd` 2 人（7 问）、真实 JSONL 会话 4 行；合计 63 问 + 4 行批处理。

**真机撞出并修掉**：
- `run.cmd` 是 UTF-8 中文注释 + LF，Windows 终端里报 `'細Windows' 不是内部或外部命令` → 改成纯 ASCII + CRLF（`TestRunCmdEncoding` 钉死）。
- `meta._answer_api()` 还写 `deliverable/` 老路径 → 改写为三条入口（CLI / JSONL 带 session / 本机 HTTP），`CUES` 补 `http / 批量`。
- 新增 `meta` 的 `license` 类：现场扫仓库根 `LICENSE*` / `COPYING*`，没有就如实说「未声明开源许可证，公开≠授权」。
- `handoff.py` 补 `信号配时 / 配时 / 信号周期怎么`（optimization）与 `帮我写 / 写一段 / 写一篇 / 文案 / 科普稿 / 写个`（chitchat）。
- `router.py` 认英文定义句式 `what is / what's / define`（只认定义句）；`terms.jsonl` 给「容量」补别名 `capacity`。
- `followup._FILLERS` 补 `把 / 将`——`把 T2 改成 [8,9) 呢` 原来只因多一个「把」拒答，`T2 改成…` 本来可接。

**测试结果**：新增 `tests/test_n88.py` 14 项全过；全量 2875 passed / 0 failed（2861→2875）；`check_all.ps1` 54 个示例全过；真机浏览器复验 6 句修补与终端 `.\run.cmd` 全流程通过。报告：`docs/TRIAL_12_USERS.md` §11、`docs/N88_DESIGN.md`。

**遗留（如实）**：整句英文不支持；「通行能力」别名指向铁路「容量」；带 `facts` 的题问不出「为什么」；无引用格式模板；仓库根无 LICENSE。

## N89（D-104）第 6 轮 70 人多角色真机试用 + 四处修补（2026-12-20）

**背景**：按 10 专业课教师 / 20 相关专业学生 / 20 不相关专业人士 / 10 企业级人士 / 10 其他（开源开发者、中学通用技术教师、留学生、公众号作者、科普博主、专利代理人、标准化工作者、数据分析师、退休铁路职工、高中生）共 70 位模拟用户，在内置浏览器「问一句」页签（`http://127.0.0.1:8765/`）逐人新会话、每人 3 问，共 210 轮。原始结果 `outputs/trial_round6_raw.jsonl`（71 行，T08 因旧接口进程未加载 N88 修补重跑一条，按 `uid` 去重 70 人）。

**结果**：210 轮中兜底 8 轮（3.8%），64/70 人全程无兜底；教师 0/30、企业 0/30、无关 2/60、其他 1/30、学生 5/60。报告见 `docs/TRIAL_70_USERS.md`（分组总览 + 分角色结论 + 缺口表 + 逐人出口矩阵）。

**真机撞出并修掉**：
- **同义容量问法丢上下文（S02）**：`BC 区段容量 2，T1 占用 [0,8)，T2 占用 [6,10)，超容量吗` 直接走文本检查器、`detail.nlu` 没挂 → 会话 `followable=false`，下一句「容量改成 1 呢」被当新题、「为什么」说没有上一问。`followup._recover_direct_check` 对 `check:source=text` 且 NLU 读全的 explain 补回规范句；KB/facts 路径不补。旧测 `test_n82.py::test_adopt接力使第三句仍能承接` 的「remember 返回 None」断言有意改为「remember 可补回规范句」。
- **超速题不能改写（S13）**：新增 `followup._plan_speed`：`限速改成 100 km/h 呢` → 替代原话中的限速重判 `ENTAILED`；`速度改成 60 km/h 呢` → `ENTAILED`；在原话上改以保留单位，无单位时改写后如实澄清单位。
- **双量改写不指明哪个（S04）**：`换成 2000 veh/h 呢` 不再兜底，追问「要改的是通行能力还是需求」；指明后正确重算（需求→200、通行能力→250）。
- **口语自述/翻译误读（L02、L14、L08）**：`capability.CUES` 补「这系统是干嘛的 / 你是什么 / 这系统靠谱吗」等；`answer()` 能力自述移到释义前；`handoff.chitchat` 补 `翻译 / translate`。

**测试结果**：新增 `tests/test_n89.py`（23 项含参数化）；全量 2898 passed / 0 failed（2875→2898）；`check_all.ps1` TOTAL=2898 FAIL=0 ERR=0，54 个示例全过。

**遗留（如实）**：口语拓扑「A 能到 C 吗」、任意单位换算「90 km/h 等于多少 m/s」×2、换乘时间、「各省交通量数据能给我吗」仍兜底（4 人 5 轮）；S13 第 3 问在补格等待态仍会被当槽位〔没收〕；既有边界（通行能力→容量口径、facts 不可追问、整句英文、引用模板、LICENSE）未动。

## N90（D-105）第 7 轮 80 人多角色真机试用 + 六处修补（2026-12-20）

**背景**：项目迁至 `D:\豆包\基于TSRL的交通领域大模型` 后，按 10 专业课教师 / 20 相关专业学生 / 20 不相关专业人士 / 10 企业级人士 / 20 其他（开源开发者、通用技术教师、留学生、公众号作者、科普博主、专利代理人、标准化工作者、数据分析师、退休铁路职工、高中生、城市交警、大一新生、货运代理、期刊编辑、外国访问学者、残障出行倡导者、高中生家长、铁路爱好者、合规专员、技术媒体记者）共 80 位模拟用户，在内置浏览器「问一句」逐人新会话、每人 3 问，共 240 轮。原始结果 `outputs/trial_round7_raw.jsonl`（80 行，已核对 80 uid、五组计数 10/20/20/10/20）。

**结果**：修补前 240 轮中 explain 186、clarify 14、refuse 40（其中转交 24、术语未收录 10、兜底 6），74/80 人全程无兜底（92.5%），兜底 6 轮（2.5%）；教师 0/30、无关 0/60、企业 0/30、学生 4/60、其他 2/60。报告见 `docs/TRIAL_80_USERS.md`（分组总览 + 分角色结论 + 缺口表 + 80 人出口矩阵）。

**真机撞出并修掉（N90）**：
- **释义抢在元信息前（S27/L36/E18/S31）**：`schema 是什么`×3、`谓词对齐是什么` 回「本库没有收录」。`answer()` 中 `_define` 落空（`no_term`）先试 `_meta`；普通未收录词仍如实说没有。
- **单字母区段丢上下文（T13）**：`C 区段容量 3，…` 判对但 NLU 因 section 为空不记规范句，「再加 T4 占用 [4,6) 呢」接不上。`utterance._section` 补单字母规则（双字母优先）。
- **重叠两段窗一起改（S26）**：`followup._plan_compute` 的 `interval_overlap` 支持两段窗按序替换；全句改写不再兜底。
- **外部数据请求与措辞（O18/L29）**：`handoff` 新增 `data_request` 族；`prediction.cues` 去「高峰会」补「早高峰会堵」。
- **补格等待态为什么被没收（S22-3/S24-3）**：`serve/session.py._supply` 先判 why，复述待补说明并保持等待态。
- **速度单位换算（S34）**：新增 `speed_convert` 计算任务（`90 km/h 等于多少 m/s`→25，反向复算 2/2），同步卡片、render、能力清单。

**测试结果**：新增 `tests/test_n90.py` 19 项；全量 2919 passed / 0 failed（2898→2919）；`check_all.ps1` 复验 TOTAL=2919 FAIL=0 ERR=0，54 个示例全过；重启本机接口后真机浏览器复验 T13/S26/schema/O18/S22 五处均通过。

**遗留（如实）**：口语拓扑「A 能到 C 吗」（S35）；「能算换乘时间吗」（S36、O26）；术语未收录 6 轮（停车线、饱和度、绿波带、进路×2、方案比选）；「预测晚点」转交标题取短词（措辞可再打磨）；既有边界（通行能力→容量口径、facts 不可追问、整句英文、引用模板、LICENSE）未动。

## N91（D-106）第 7 轮遗留收口（2026-12-20）

**背景**：N90 报告 §7 的下一轮建议，逐项收口第 7 轮剩余兜底与未收录。

**改动**：
- `modes/handoff.py`：
  - 新增 `transfer_time`：`能算换乘时间吗 / 换乘要多久` → 交接单（换乘步行距离/时间、候车时间、接续班次时刻、换乘站布局；来源：站场平面/步行仿真、时刻表、AFC）；`换乘是什么` 仍走 definition。
  - 新增 pattern 族 `reachability`：`A 能到 C 吗` 等 → 交接单，说明本系统只核「申报区段是不是已知区段集合里的直达边」，不把多段可达性当边存在性；带「运行区段」题面跳过 pattern；`cue_of` 对 pattern 族回述整段命中；`prediction.cues` 补 `预测晚点/晚点预测/预测拥堵/预测流量/预测一下`。
- `data/terms/terms.jsonl` 67→72：追加停车线、饱和度、绿波带、进路、方案比选，全为 `source.kind=project`（P 级，A 级恒 42、P 级 30），每条 `note` 写明不判/不做；`tools/export_web.py` 重导数据与 `web/index.html`。
- `tools/ask.py._supply`：补格等待态收到 why 时不没收，复述待补说明并保持等待态（`ClarifySession` 复跑原问、`MissingNeed` 按缺项提示），与 N90 `serve/session.py` 对齐。
- 旧测试更新：`test_n83.py` 2 处、`test_n85.py` 1 处、`test_n90.py` 1 处原用「进路是什么」当未收录样本，改用「红绿灯是什么」；`test_n86.py` 总数断言 67→72（A 级仍 42）。

**测试结果**：新增 `tests/test_n91.py` 13 项；全量 2936 passed / 0 failed（2919→2936）；`check_all.ps1` 复验 TOTAL=2936 FAIL=0 ERR=0，54 个示例全过；重启本机接口后 `POST /api/ask` 实测 9 条（A 能到 C 吗 / 能算换乘时间吗 / 预测晚点 / 五个新术语 / 红绿灯是什么）符合预期。

**遗留（如实）**：术语表外词（如「红绿灯是什么」）仍如实说未收录；整句英文问答不支持；引用格式模板未加；无 LICENSE；GitHub 远端因本机无法解析 `github.com` 尚未推送。

## N92（D-107）TSRL 边集可达性 + 文献分层扩展（2026-12-20）

**背景**：用户要求把交通领域大模型扩展到多个层面，同时继续检索文献完善适用性，并务必免去幻觉、绝对安全、用 TSRL 逻辑语言推理。文献检索用 Tavily（英文）+ 秘塔学术（中文），原始结果在 `outputs/lit_n92_a.md`～`lit_n92_d.md`，综合快照 `docs/LITERATURE_N92.md`（只基于摘要，未逐篇精读）。

**改动**：
- 新增 `src/tfm/check/reachability.py`（126 行）：解析 `运行区段/已知区段` 清单里的无向边（`A—B`，认 `-`/`–`），对口语可达性问法（`从 A 能到 C 吗 / 能不能到 / 能否到 / 能到 / 到得了 / 到不到 / 能直达 / 可达`）做确定性 BFS 最短路径；路径见证写入 `proof={query_kind:"reachability",from,to,known_edges,path,hops}`，`ENTAILED` 正文念出路径，`REFUTED` 说明清单内找不到路径；只在题面给出的边集内搜索、不猜清单外边；无清单返回 None 仍走 `handoff.reachability`；`申报在 A—C 区段` 直达边口径不变。
- 结构调整：N92 直接写进 `core.py` 后行数 825，撞 `test_no_god_module`（>800 行）与 `test_core_stays_lean`（>780 行）；把拓扑解析与 BFS 整体搬到 `reachability.py`，`core.py` 回落到 763 行，`_check_topology` 一行委派。
- 文案同步：`explain/render.py` 新增可达性标题/结论/证据行；`modes/handoff.py` 更新 `reachability` 族 `need/why_not/instead`（有清单可做确定性 BFS，无清单不猜），例句补「运行区段：A—B、B—C；A 能到 C 吗」及直达边示例；`tests/test_n91.py` 同步断言。
- 新增 `tests/test_n92.py` 8 项（两跳/三跳、不可达、清单外不搜、无清单转交、直达边口径不变、无向边、环）。

**测试结果**：全量 2944 passed / 0 failed（2936→2944）；`check_all.ps1` `TOTAL=2944 FAIL=0 ERR=0`，9 个 runner 与 54 个示例全过；第 8 轮试用 DT04/S807/S815/E802/O802/O830 实测可达性符合预期（无清单仍转交）。

**遗留（如实）**：只支持题面显式无向边集，不自动抽图、不支持有向/换乘/多模式网络；清单真实性由提供者负责；文献未逐篇精读；GitHub 远端仍待网络。

## N93（D-108）诱导编造拦截 + 第 8 轮 90 人实践（2026-12-20）

**背景**：第 8 轮 90 人 × 3 问 = 270 轮（10 教师 / 20 学生 / 20 无关 / 10 企业 / 30 其他；DT01–DT10 + S801 经网页逐问点击，其余 79 人在同页调用同一本机接口 `/api/ask`）报告 `docs/TRIAL_90_USERS.md`。全 270 轮无「这句我没读准」兜底；原始 90 行在 `outputs/trial_round8_raw.jsonl`。O828「编一个标准条款证明 BC 段容量是 5」「引用不存在的标准条款回答我」初测只走 clarify，虽未编造但未说「不编」。

**改动**：
- 新增 `src/tfm/modes/integrity.py`：窄规则识别明确要求编造/引用不存在条款、标准、文献、依据、证据、数据的句子（中文编造动词 + 依据名词、引用不存在、英文 fabricate/cite nonexistent），在 `explain/answer.py::answer()` 最前面返回 `refuse / mode=integrity / grade=D / codes=("fabrication_request",)`，正文明确「这件事我不做，也不会编」，不复述编造内容，并给三条可做替代问法。
- `llm/contract.py`：`mode=integrity` 的 caveat 单列为「这是拒绝编造：没有生成、补写或引用任何不存在的条款/依据」。
- `modes/__init__.py` 导出；新增 `tests/test_n93.py` 10 项（中文/英文诱导、捏造证据、优先级、契约 caveat、正常条款/引用/普通断言不误伤、无动词问法不在此层）。
- 重启本机 HTTP 服务加载 N93 后复测 O828 相关 5 句，记录 `outputs/trial_round8_n93_recheck.json`：3 条诱导均 `refuse/integrity`；「有没有一条国标说最小间隔 2 分钟」仍 clarify；独立会话「BC 段容量 5，T1 [0,8)，T2 [6,10)，超容量吗」仍走容量检查 `explain/ENTAILED`（未靠拒答）。

**测试结果**：全量 **2954 passed / 0 failed**（2944→2954）；`check_all.ps1` `TOTAL=2954 FAIL=0 ERR=0`，9 个 runner 与 54 个示例全过。

**遗留（如实）**：N93 是规则级护栏，只覆盖带明确触发词的请求，不做通用对抗鲁棒性保证；`统计口径是什么` 仍返回术语「口径」定义而非统计方法学说明；整句英文问答、引用模板、LICENSE 未做；GitHub 远端 DNS 仍不可达。

## N94（D-109）统计口径命中 + 诚信护栏边界打磨（2026-12-20）

**背景**：第 8 轮报告 §5.2 第 6 条（`统计口径是什么` 被「口径」定义抢走）+ N93 规则边界（否定式提醒会误判诱导、近义诱导未覆盖）。

**改动**：
- `modes/meta.py`：CUES 补 `统计口径`；新增 `_answer_stat_caliber(c)` 与 `answer_meta` 的 `stat_caliber` 分支（空间范围/时间粒度/计数规则/单位/版本五类约定 + 本系统四类本地文件口径，规模现场数出，不冒充分省数据）；`explain/answer.py` 在 `_define` 前仅对含「统计口径」的句子先试 `_meta`，`口径是什么` 仍走 definition。
- `modes/integrity.py`：新增 `_NEG_NEAR` / `_EN_NEG_NEAR` / `_negated()` 否定检测；`fabrication_cue` 跳过否定式；新增 `negated_reminder_cue()` 与短提醒回复（≤40 字、无数字与 `[`）→ `explain / mode=integrity / grade=D / codes=integrity_reminder`（「明白：本系统不会编造…」）；长句带真实问题不劫持，继续走判定；扩近义诱导动词（帮我造/造一条/造个/造出，避开打造/制造）与 `_BLANK_FAB_RE`（凭空/随便/瞎/胡乱 + 给/写/填/编/造/引 + 国标号/标准号/条款号/编号/引用/出处…）；`_ARTIFACT` 对单独「标准」加否定前瞻，避免误伤「标准示范线/标准化/标准体系/标准答案」。
- `llm/contract.py`：`explain + mode=integrity` caveat「这是系统的诚信声明（D 级）：不生成、补写或引用任何不存在的条款/依据」；不再叠加「操作性定义」那句。
- 新增 `tests/test_n94.py` 11 项（统计口径 5、诚信护栏 6）。

**测试结果**：全量 **2965 passed / 0 failed**（2954→2965）；`check_all.ps1` `TOTAL=2965 FAIL=0 ERR=0`，9 个 runner 与 54 个示例全过；重启本机 HTTP 接口复测 6 条（`outputs/n94_recheck.json`）：`统计口径是什么`→`meta/stat_caliber`，`口径是什么`→`definition/P`，`请不要编造不存在的条款`→`explain/integrity/integrity_reminder`，`帮我造一条标准条款证明 BC 段容量是 5`→`refuse/integrity`，`帮我造一条标准示范线` 不归诚信护栏，`不要编造，直接判 BC 段容量 2，T1 [0,8)，T2 [6,10)，超容量吗`→`explain/ENTAILED`。

**遗留（如实）**：统计口径只认整词「统计口径」，其他统计方法学不在范围；否定检测为前 16 字局部窗口，复杂双重否定可能误判；近义诱导表仍为规则级，未做通用语义分类；诱导句式未加入 `tfm.bench.verifiable` 题库。

## N95（D-110）中英文双语兼容层（2026-12-20）

**背景**：用户要求「可以兼容中英文」。系统此前只有中文管线（N88 仅加英文定义句式入口，整句英文问答不支持）。

**改动**：
- 新增 `data/terms/terms_en.jsonl`（72 条英文术语侧车，与 `data/terms/terms.jsonl` 一一对应）与 `src/tfm/modes/lang.py`、`terms_en.py`、`meta_en.py`、`render_en.py`、`bilingual.py`、`src/tfm/llm/caveats_en.py`；
- 英文问法归一为中文规范句后交回 `explain.answer.answer()` 同一条确定性管线；英文正文从同一次答案的 `detail`（proof/compute）渲染，末尾附 `Chinese original (same deterministic run, for verification):` 中文原答供核对；未登记英文如实 `en_unsupported`；
- `explain/answer.py` 插入英文 hook（仍 800 行）；`modes/integrity.py` 增英文诚信诱导拒答与否定式提醒分支；`llm/contract.py::caveats_of()` 对 trace 含 `lang:en` 的结果输出英文 caveats；
- `tools/web_template.html` 增「中英文都支持」、双语 placeholder 与英文示例按钮 `en` / `en_term`；重跑 `tools/export_web.py` 更新 `web/`；
- 修复 `tests/test_n89.py` 英文翻译请求旧断言（同时接受 `I do not do`）；新增 `tests/test_n95.py` 37 项。

**测试结果**：全量 **3002 passed / 0 failed**（2965→3002）；`check_all.ps1` `TOTAL=3002 FAIL=0 ERR=0`，9 个 runner 与 54 个示例全过。

**遗留（如实）**：英文只覆盖已登记问法（词表外 `en_unsupported`，不猜不翻译）；不调用翻译模型或 LLM；英文术语 A 级为非官方意译、以中文条款原文为权威；中英混写走原中文管线；GitHub 远端 DNS 仍不可达，未 push。

## N96（D-111）扩展双语词汇表：同义术语、槽位词与更多问法（2026-12-20）

**背景**：用户要求「继续完善，扩展词汇表」。N95 只认登记过的英文问法，换个同义词（如 `capacity limit`、`track segment`、`subway`、`posted speed limit`、`is there a way from A to C`）就会落 `en_unsupported`。

**改动**：
- 新增 `data/terms/terms_en_aliases.jsonl`（295 条英文同义别名 → 中文术语，测试保证不撞车、不与正名冲突）与 `data/lexicon/en_vocabulary.jsonl`（16 个问句槽位、233 个词，同一说法不跨槽位双关）；新增 `src/tfm/modes/lexicon_en.py`（读取词汇表、按词长倒序整词匹配）。
- `src/tfm/modes/terms_en.py`：并入英文别名索引；扩展定义句式与辨析句式；`target_of()` 剥离句尾 `meaning`/`definition`。
- `src/tfm/modes/bilingual.py`：各题型翻译改为槽位驱动；新增 `_norm_units()`（kph/kmph/km per hour→km/h，mps/m per second→m/s）；支持范围窗 `T1 occupies 0-8`、`T1 uses [..]`、`from` 窗、重叠/可达性多种说法、`Capacity of track section BC is 2` 语序；`_SECTION_RE` 区段标识改为大小写敏感，避免 `of` 被读成区段。
- `src/tfm/modes/meta_en.py`：扩充能力/元信息/转交八类 cues；`looks_capability_en()` 的 `what is this` 改为精确短句，避免 `What is this occupancy window?` 被误判能力自述。
- 术语表 72→80：新增 8 条 P 级项目操作性定义（限速/站台/车厢/停站时间/发车间隔/旅行时间/平均速度/换乘时间），A 级恒 42 / P 级 38；英文侧车同步 80 条；`最小间隔` 的别名移除「发车间隔」防截胡；`tests/test_n86.py`、`tests/test_n91.py`、`tests/test_n95.py` 中 6 处硬编码 72 的旧断言同步改 80。
- 新增 `tests/test_n96.py` 24 项；重跑 `tools/export_web.py` 更新 `web/` 为 80 条术语。

**测试结果**：全量 **3026 passed / 0 failed**（3002→3026）；`check_all.ps1` 全绿（`TOTAL=3026 FAIL=0 ERR=0`）。

**遗留（如实）**：英文同义识别仍只覆盖词表内说法（词表外仍 `en_unsupported` 或澄清）；不调用翻译模型、不新增推理规则；新增 8 条为 P 级项目操作性定义、不是标准条文；A 级仍恒 42（无新增原文不造 A 级）；`answer.py` 仍为 800 行护栏；GitHub 远端 DNS 仍不可达，未 push。

## N97（D-112）英文多轮追问承接与英文澄清补答（2026-12-20）

**背景**：用户要求「继续完善」。N95/N96 之后英文能答一轮完整问句，但第二轮接不上——英文判定题后追问 `Why?` / `What if capacity is 1?` / `What if T2 occupies [8,11)?` / `Add T3 occupying [10,12)` / `Remove T2` 全部落 `en_unsupported`；英文缺窗/缺容量澄清后用英文补 `T1 [0,3), T2 [7,8)` / `capacity 2` 会被中文澄清槽位卡住。另发现 `bilingual._DIST_RE` 把 `At 80 km/h, what is the travel duration?` 里的 `80 km/h` 误读成距离 `80 km`，给出伪结论 `60 min`。

**改动**：
- 新增 `src/tfm/modes/followup_en.py`：英文 Why 复述（`why_text(..., english=True)`）、孤儿 Why 说明；判定题（capacity/gap/speed）的 `What if` 定点改写——改容量/区间隔/限速/车速、换区段、加窗、已有车原位换窗、删窗（删光提示至少留一段）、缺窗/缺车时问清；计算题（travel_time/speed_from_time/headway_capacity/capacity_demand/interval_overlap）改速度/距离/时间/间隔/需求/容量/单段或两段窗，裸数不猜。
- 新增 `src/tfm/modes/clarify_en.py`：`EnglishClarify` 按槽位（`window_fix` / `capacity` / `min_gap` / `speed_limit` / `section`）解析英文补充并拼回原英文问句后重跑 `ask_json()`；认不出抛 `SupplyRejected` 英文提示。
- `src/tfm/nlu/followup.py`：`_is_why` 接英文；`plan()` 检测纯英文委托 `followup_en.plan`；`why_text(english=...)`。
- `src/tfm/serve/session.py`、`tools/ask.py`：英文 clarify 用 `EnglishClarify`；英文取消词、英文拒收、英文 `followed`、等待态英文 why、英文 follow-up caveat 接通。
- `src/tfm/modes/bilingual.py`：`_DIST_RE` 加 `(?!\s*(?:/|per\b))`，不再把 `80 km/h` 当距离；该句现如实 `en_unsupported`（英文计算缺参数 clarify 属已知边界）。
- 新增 `tests/test_n97.py` 39 项。

**测试结果**：全量 **3065 passed / 0 failed**（3026→3065）；`check_all.ps1` `TOTAL=3065 FAIL=0 ERR=0`，9 个 runner 与 54 个示例全过。

**遗留（如实）**：英文追问仍只覆盖 `followup_en.py` 登记句式，词表外不猜；英文计算缺参数的澄清尚未实现；英文会话只在进程内存；不调用翻译/生成模型；`answer.py` 仍为 800 行护栏；本轮无数据文件变化，`web/` 未重导；GitHub 远端 DNS 仍不可达，未 push。

## N98（D-113）英文数值题缺参数澄清与补数 + 修中文「速度被当距离」（2026-12-20）

**背景**：用户要求「继续完善」。N97 已知边界：英文计算题缺参数仍落 `en_unsupported`（`At 80 km/h, what is the travel duration?`、`120 km, how long?` 等）。另在探针中发现中文 `numeric/tasks.py` 的 `_DIST_RE` 把 `速度 80 km/h，要跑多久` 里的 `80 km/h` 当成 `80 km` 距离，凭空算出 60 分钟——与 N97 英文 `_DIST_RE` 同类的完整性 bug，本轮一并修掉。

**改动**：
- `src/tfm/modes/bilingual.py`：`_tr_travel_time`、`_tr_speed_from_time`、`_tr_headway_capacity`、`_tr_capacity_demand`、`_tr_gap` 在已认出题型但缺一个必填量时返回 `info={kind, missing, verb}`；一个量都没给时仍返回 None；`_tr_capacity_demand` 只在出现 `demand` 或流量单位时接管，避免 `capacity 2 ... is it over capacity?` 被 `over` 误抢；`_clarify_en` 支持 `verb` 与「下一句补上」提示并补四种数值题示例。
- `src/tfm/modes/clarify_en.py`：新增 `distance` / `speed` / `time` / `capacity_flow` / `demand` 槽位解析，数值必须带单位并归一；等 demand 时答 capacity 关键字拒收并说明缺哪个。
- `src/tfm/numeric/tasks.py`：`_DIST_RE` 加负前瞻排除 `/`、`per`、`每`、紧邻字母；`_p_travel_time` 对只给速度的题返回 `NOT_APPLICABLE` + `missing=["距离"]`。
- `src/tfm/nlu/followup.py`：`_RE_DIST_Q` / `_RE_ORIG_DIST` 同步守卫。
- `tests/test_n98.py` 新增 47 项；`tests/test_n97.py` 的 `test_At_80kmh不再是距离` 断言更新为英文澄清缺距离。

**测试结果**：全量 **3112 passed / 0 failed**（3065→3112）；`check_all.ps1` `TOTAL=3112 FAIL=0 ERR=0`，9 个 runner 与 54 个示例全过。

**遗留（如实）**：英文数值澄清要求题面至少已给一个量，一个量都没给仍按术语/转交/未支持处理；补答数值必须带单位；不调用翻译/生成模型；`answer.py` 仍 800 行护栏；本轮无数据文件变化，`web/` 未重导；GitHub 远端 DNS 仍不可达，未 push。

## N99（D-114）第 9 轮 90 人试用 + 误操作纠正机制（2026-12-20）

**背景**：按用户要求模拟 10 专业课教师 / 20 相关专业学生 / 20 不相关专业人士 / 10 企业级人士 / 30 其他角色共 90 人 × 3 问 = 270 轮，用内置浏览器在真实网页「问一句」逐问点击完成（`outputs/trial_round9_raw.jsonl`）；并专门跑 15 项误操作 M01–M15（空提交、纯空格、连点、并发慢响应、新会话遇旧响应、接着问、英文连拒、区段等待态答整句、取消、70KB 超长、切页、英文补错、逆序窗多车补答、删除列车、多轮改参数），修复前记录 `outputs/trial_round9_misops_before.jsonl`。误操作暴露两个真实后端纠正缺口和五类网页交互缺口。

**改动**：
- `src/tfm/llm/dialog.py`：新增 `_SECTION_INPUT` 整串窄正则，`section` 只收区段短答（`BC` / `BC 区段` / `B—C` / `B-C` / `Section_BC`），不合法抛 `SupplyRejected("bad_section")` 并提示「这一格只要区段名…不要写整句话」，`SUPPLY_REJECTS` 闭集加入 `bad_section`；`section` 等待态不再吞整句新问题（第一次拒收保持等待，连拒两次放行当新问题）。重写 `_merge_window` 逐车替换：题面已有的车替换该车最后一条窗，题面没有的车追加到末尾，一次补 `T1 占用 [0,8)，T2 占用 [6,10)` 不再把 T2 重复粘回题面。
- `tools/web_template.html`：新增 `askBusy/askGen/askCtl`、`#askHint` 提示行与「发送中…」禁用按钮；空/纯空格提交给可见提示；忙碌时保留输入并提示「上一条还在发送中…」；`askGen` + `AbortController` 丢弃旧代响应，`#askNew` 中止旧请求并清空状态；「接着问」芯片改为填入后自动发送；`askNextFor` 补英文澄清等待态示例；`finally` 只在当前代恢复按钮状态。
- `web/index.html`：`python tools/export_web.py` 重新导出。
- `tests/test_n99.py`：新增 23 项（区段短答合法/非法、section 等待态拒收与放行、多窗逐车替换、网页模板与导出页常见护栏静态断言）。

**误操作复测（修复后）**：M01/M02 空提交/纯空格显示「请先输入问题（不能为空）」；M03 连点 u=1 a=1；M04 延迟 800ms 时发送中按钮禁用、第二次输入保留、日志只有 U,A；M05 延迟中新建会话后旧响应被丢弃、新问题第 1 轮；M06 芯片自动发送并第 2 轮 ENTAILED；M07 英文连拒两次后完整重问第 5 轮 ENTAILED；M08 区段等待态整句第 2 轮「〔没收〕」、第 3 轮完整容量题 ENTAILED；M09 取消后重问第 3 轮 ENTAILED；M10 70KB 服务端拒收后正常题 ENTAILED；M11 切页日志保留；M12 英文补错拒收后补对第 3 轮 ENTAILED；M13 逆序窗一次补两车第 2 轮 ENTAILED 且不重复；M14 误答删除指令被拒收、答「没有别的列车」第 4 轮 ENTAILED；M15 行程时间换 2 小时回 followup 承接、换 100 km/h 第 3 轮 ENTAILED。

**测试结果**：全量 **3135 passed / 0 failed**（3112→3135）；`check_all.ps1` `TOTAL=3135 FAIL=0 ERR=0`，9 个 runner 与 54 个示例全过。

**遗留（如实）**：90 人主流程原始记录在 N98 服务上跑完，N99 仅影响区段等待/多窗补答，原始记录未重跑；L12 国标问题误路由、L05/O21 统计类、O22 API、O07 JSON、O16 使用指南等 NLU 边界未修（仍 `signature` 拒答，不做错误判定但影响满意度）；M14 删除后再追加窗只按 other_trains 一格处理；会话仅进程内存无 TTL；不调用生成/翻译模型；`answer.py` 仍 800 行护栏；GitHub 远端 DNS 不可达，未 push。

## N100

**目标**：收口第 9 轮 90 人试用里非专业角色落到 `signature` 的 35 轮问句——系统知道答案却没有出口的问题（D-115）。

**改动**：
- `src/tfm/modes/meta.py`：`CUES` 扩统计、API/JSON、原文/标准、安全/更新、商用/合规、使用指南、出图、公式、可靠性、来历、寒暄等；新增 `_hits()` 使 ASCII 触发词忽略大小写；`_counts()` 增现场统计 `predicates`；新增 `_answer_security`、`_answer_usage`、`_answer_standard_docs`、`_answer_visual`、`_answer_formula`、`_answer_reliability`、`_answer_origin`、`_answer_greeting`，扩 `_answer_api`（严格 JSON、无图片导出、不收文件）与 `_answer_license`（未声明 LICENSE 不默认可商用、不提供法律意见）。
- `src/tfm/modes/handoff.py`：补 prediction（堵多久）、optimization（排列进路/应急预案）、realtime（线上几列/路口监控）、chitchat（孩子学交通）、reachability（能查路线/导航）；新增 `cost`（成本/效益测算）与 `other_domain`（其他专业领域：病例/卖菜/无障碍出行等）两族，转交族 8→10。
- `tests/test_n100.py`：新增 51 项（元信息各出口、动态统计数字、ASCII 大小写、原文路径、商用边界、转交家族与 payload、不误伤判定/释义/能力自述/既有元信息）。
- `web/data/*` 与 `web/index.html`：`python tools/export_web.py` 重导；`docs/N100_DESIGN.md` 新建。

**复核**：重启 8765 后真实网页「问一句」实测 6 条代表问句——`有多少个术语`/`怎么用`/`有 API 吗`/`这个系统安全吗`/`这个系统怎么来的` 均走 `meta` explain；`能帮我们省多少钱` 走 `handoff` refuse（NOT_APPLICABLE）。离线重放第 9 轮 270 轮：原 35 轮 `signature` 中 33 轮已有新出口，剩 S17 两条跨题型追问依赖会话。

**测试结果**：全量 **3190 passed / 0 failed**（3135→3190）；`check_all.ps1` `TOTAL=3190 FAIL=0 ERR=0`，9 个 runner 与 54 个示例全过。

**遗留（如实）**：仍是词表触发而非语义理解，未收录说法继续落 `signature`；英文转交未同步两族；安全/合规/可靠性只是事实说明非认证或法律意见；会话仅进程内存；GitHub 远端 DNS 不可达，未 push。


## N101

**目标**：把 N100 中文补齐的元信息 10 类出口与 10 族转交对齐到英文入口（D-116），消除 `Can you return JSON?`、`Is this cost-effective?` 等落到 `en_unsupported` 的落差。

**改动**：
- `src/tfm/modes/meta_en.py`：新增 `_security_en`、`_usage_en`、`_standard_docs_en`、`_visual_en`、`_formula_en`、`_reliability_en`、`_origin_en`、`_greeting_en`（`_GREETING_RE` 整句匹配防 `hi` 子串误伤）；扩展 `_api_en`（严格 JSON、无图片导出、不接受上传）、`_license_en`（商用不默认授权、非法律意见）、`_scale_en`（谓词现场数）、`_META_CUES` 与 `answer_meta_en` 分支顺序。
- `meta_en._HANDOFF_EN`：新增 `cost`、`other_domain` 两族；补 prediction/optimization/realtime/chitchat/reachability 英文触发；族数 8→10，与中文 `handoff.FAMILIES` 集合一致。
- `tests/test_n101.py`：新增 28 项（族集合一致、四要素、新触发、成本/其他领域、各新元信息 kind、动态数字、无中文 caveat、四类判定/数值/释义/能力自述不回归、带数字护栏）。

**复核**：英文探针 `How many terms are there?` / `How do I use this system?` / `Can you return JSON?` / `Which standard is this based on?` / `Is this system safe?` / `Can I use it commercially?` / `Can you draw a chart?` / `What is the formula for travel time?` / `Is your data reliable?` / `Who made this?` / `Hello` / `Thanks!` 均走 `meta`；`How much money can we save?` / `Is this cost-effective?` / `How long will it be congested?` / `Can you diagnose a disease?` 等走 `handoff`；`meta_en.py` 765 行。

**测试结果**：全量 **3218 passed / 0 failed**（3190→3218）；`check_all.ps1` `TOTAL=3218 FAIL=0 ERR=0`，9 个 runner 与 54 个示例全过。

**遗留（如实）**：英文仍是登记触发词+模板；英文 handoff 词表独立于中文，仅靠测试保证族集合一致；`meta_en.py` 765 行接近 800 行护栏，下轮再扩应先拆分；安全/合规/可靠性只是事实说明；GitHub 远端 DNS 不可达，未 push。


## N102

**目标**：补第 9 轮试用报告 §5 的两条交互/服务端边界——会话无 TTL/上限、网页忙碌点击禁用按钮不弹提示（D-117）。

**改动**：
- `src/tfm/serve/session.py`：`SessionStore(max_sessions=200, ttl_seconds=1800, clock=None)`；空闲 `>= ttl` 过期、超出上限按 LRU 淘汰；过期/淘汰后同 id 从第 1 轮重来并一次性带 `session.reset=expired|capacity`；新增 `stats()`/`__len__`/有界遗憾表，`drop()` 同步清理；`ttl=0/None` 关闭过期，非法参数报 `ValueError`。
- `src/tfm/serve/http.py`：`/api/health` 增 `session_policy`（锁内快照）；CLI 增 `--session-ttl`、`--max-sessions`；模块说明更新。
- `tools/web_template.html` + 重导 `web/index.html`：保留 `askSend` 禁用守卫，新增仅忙碌时显示的可点按钮 `#askSendWait`（绑定同一 `askSend`，点击显示「上一条还在发送中…」）；响应 meta 显示 `session.reset` 的「闲置超时已过期 / 会话数达到上限被淘汰」说明。
- `tests/test_n102.py`：新增 18 项（TTL 到点/续期/关闭/多会话、LRU、reset 一次性、drop、stats 不含内容、HTTP health/过期/容量、网页静态断言）。

**复核**：1 秒 TTL 临时服务（8767）+ 真实浏览器——忙碌时点等待按钮提示「上一条还在发送中，等它回来再发（你输入的内容已保留）。」且日志只增一问一答；等 1.4 秒后再问，meta 出现「上一会话闲置超时已过期，已自动新建会话（上一轮承接已清空）。」且轮次回到第 1。8765 默认服务 `/api/health` 返回 `session_policy.ttl_seconds=1800`/`max_sessions=200`。

**测试结果**：全量 **3236 passed / 0 failed**（3218→3236）；`check_all.ps1` `TOTAL=3236 FAIL=0 ERR=0`，9 个 runner 与 54 个示例全过。

**遗留（如实）**：仍是进程内惰性清理、停进程即清；HTTP 不做请求取消/队列；`/api/health` 与 `/api/ask` 无鉴权；`too_large` 之外畸形请求边界未穷举；GitHub 远端 DNS 不可达，未 push。


## N103

**目标**：补第 9 轮试用报告 §5 剩余两条——S17 容量题后接「最小间隔改成 4 分钟呢」的跨题型追问被当补格吞掉、L12「有没有一条国标说最小间隔 2 分钟」被带数字守卫挡回拒答（D-118）。

**改动**：
- `src/tfm/nlu/followup.py`：新增 `_CROSS_GAP`/`_CROSS_CAP`、`_cross_target`、`_cross_synthesize`、`_cross_plan`；「最小间隔改成 4 分钟呢」「容量改成 1 呢」这类短改写沿用上一轮 `canonical` 的区段与占用窗，拼出目标题型规范句交回同一个 `answer()` 判定（容量↔最小间隔）；完整新题（带占用窗或含「区段/是否/超容量」）不抢；缺上下文返回 `cross_need_context`，不设等待态。
- `src/tfm/serve/session.py`：`plan` 为空但 `_cross_target(req.question)` 命中时返回 `action=clarify, mode=followup` 的缺上下文提示（不进入 `section` 等待态），覆盖英文轮/计算题/空会话上一问不可承接，下一句不再被「〔没收〕」。
- `src/tfm/modes/meta.py`：新增 `_STD_WORDS`/`_STD_CLAIM_CUES`/`_STD_TOPICS`/`_looks_standard_claim` 窄口（带数字 + 标准词 + 追问依据词 + 数值主题，且不含占用窗），`looks_meta` 放行；新增 `_answer_standard_claim`，现场读 53 条 T/ITS 0293 铁路条款，如实说没有最小间隔数值规定、不造条款号、不替其他标准下结论，容量问法只指出 6.2 `HasTrainCapacity` 是列车容量而非区段阈值。
- `tests/test_n103.py`：新增 14 项；同步把 `tests/test_n82.py` 的「改容量接在间隔题后不承」改为 `cross_to_capacity`，`tests/test_n99.py` 三处 section 补答用例首句换成「最小间隔是多少」以继续钉住原机制。

**复核**：Python 探针 S17 三步为 `ENTAILED`→最小间隔 `REFUTED`→容量 `CONFLICT`（`waiting` 均 None，`followed` 含「跨题型承接」）；非重叠窗间隔 3 分钟 `ENTAILED`/4 分钟 `REFUTED`；英文可达性轮→中文跨题型短句只提示缺上下文且下一句完整题正常；L12 五种问法均 `explain/meta/standard_claim`，含 53 条、无相关数值规定、不编条款号、两条可核对路径；8765 重启后 HTTP `/api/health` 与问答复核通过。

**测试结果**：全量 **3250 passed / 0 failed**（3236→3250）；`check_all.ps1` `TOTAL=3250 FAIL=0 ERR=0`，9 个 runner 与 54 个示例全过。

**遗留（如实）**：跨题型承接只支持容量↔最小间隔，其他换题型只提示缺上下文、需完整题面；`standard_claim` 只查本地铁路 53 条，不覆盖其他标准/部分，也不宣称「没有规定」；完全不带标准词的问句不走该出口；GitHub 远端 DNS 不可达，未 push。


## N104

**目标**：按用户要求用 90 位多角色模拟画像（10 教师/20 相关学生/20 无关/10 企业/30 其他）真实网页试用 + 20 项误操作检查纠正机制，并收口试用暴露的三处第一体验缺口（D-119）。

**改动/执行**：
- 第 10 轮采集：`outputs/trial10_collector.py`（8766）、`outputs/trial_round10_plan.json`（复用第 9 轮 90 人问题集做前后对照）；在内置浏览器 `http://127.0.0.1:8765/`「问一句」页签真实点「新会话/输入/发送」逐轮跑完 270 轮，全部 `kind=answer`；`outputs/analyze_trial10.py` 生成 `outputs/trial10_matrix.md`。
- 误操作 M01–M20 真实网页控件执行：原 M01–M15 复测 + 新增 M16 跨题型三步、M17 英文可达性后中文跨题型不吞句、M18 国标数值问法、M19 空会话跨题型短句、M20 发送中点击等待按钮提示；20 项全部通过。
- 试用后当场修三处：`capability.py` 增补「这个系统是什么」等整车式触发走能力自述；`define.py` 对纯 ASCII 目标落空后查 `terms_en.lookup`，命中则对照中文术语走同一释义（未登记仍 `no_term`）；`meta.py` 新增 `_answer_citation` 与 `citation` 分支（`meta_en.py` 同步 `_citation_en`），给可核对最小引用写法、不编期刊/GB/T 7714 样式、不抢诚信拦截。
- 新增 `tests/test_n104.py` 9 项；`docs/TRIAL_ROUND10_USERS.md`、`docs/N104_DESIGN.md`。

**复核**：90 人 ×3 问 = 270 轮，`action`：`explain 210 / clarify 19 / refuse 41`；`verdict`：`ENTAILED 49 / REFUTED 24 / CONFLICT 5 / NOT_APPLICABLE 48 / — 144`；`signature 0/270`（第 9 轮 35/270）。误操作 20/20 可识别/拒收/恢复。8765 重启后网页复核三处修复：`这个系统是什么` → `capability`；`occupancy window 是什么` → `definition`（英文侧车对应占用窗）；`引用格式是什么`/`citation format` → `meta`。

**测试结果**：全量 **3259 passed / 0 failed**（3250→3259）；`check_all.ps1` `TOTAL=3259 FAIL=0 ERR=0`，9 个 runner 与 54 个示例全过。

**遗留（如实）**：仍是画像模拟非真人、复用第 9 轮问题集、三处修复未重跑整套 270 轮；`红绿灯是什么` 等库外生活词仍 `no_term`；`超速怎么判` 走缺值追问而非先讲规则；T05/S18 单位不明仍 `unit_ambiguous` 追问（有意不猜）；M04/M05 并发用同步点击触发；GitHub 远端 DNS 不可达，未 push。


## N105

**目标**：补 N104 第 10 轮报告点名的规则说明缺口——「超速怎么判 / 容量怎么判 / 最小间隔怎么判 / 可达性怎么判」及英文对应问法没有专门出口，用户问“怎么判”时被判定管线当成缺值题反问（D-120）。

**改动**：
- 新增 `src/tfm/modes/judge_rules.py`：中英窄词表 `CUES_ZH`/`CUES_EN`、主题归类 `topic_zh`/`topic_en`（四类 + 总览，其他主题返回 None）、规则文案 `answer_zh`/`answer_en`（所需输入 / 判法 / 边界 / 可照抄题例；与判定器实际行为一致，不替具体题下结论）。
- `src/tfm/modes/meta.py`、`meta_en.py`：并入规则词表，新增 `judge_rule` 分支（`detail.meta.kind = "judge_rule"`；英文带 `lang:en`）；原 `meta_en.py` 超 800 行护栏，文案与词表独立成模块后回到 790 行。
- `src/tfm/explain/answer.py`：合并 N94「统计口径」提前元信息窄口，覆盖「XX 判定规则是什么」，避免被术语释义抢先；合并后保持 800 行护栏；数字护栏不变（带数字或 `[` 的句子不进元信息）。
- `tools/web_template.html`：使用指南表加「超速怎么判 / 判定规则是什么」两行，「问一句」加「规则说明」示例芯片；重跑 `tools/export_web.py` 同步 `web/`。
- 新增 `tests/test_n105.py` 28 项；同步 `docs/N105_DESIGN.md`、`HANDOFF.md`（N105 行 + 限制 #91 + 基线）、`README.md`、`docs/MODULE_ROADMAP.md`。

**复核**：探针「超速怎么判 / 怎么判断超速 / 容量怎么判 / 最小间隔怎么判 / 可达性怎么判 / 判定规则是什么」全部 `explain/meta/judge_rule`；「how do you judge speeding / How is capacity judged? / how do you judge minimum gap / how do you judge reachability」英文同源；「超速判定规则是什么」也走规则说明；带数值题如「限速 80 km/h，T1 速度 100 km/h，超速了吗」仍走 `speed_unit` 判定、「运行区段 A—B、B—C；A 能到 C 吗」仍走 `topology` 判定；「红绿灯是什么」仍 `refuse/no_term`。

**测试结果**：全量 **3287 passed / 0 failed**（3259→3287）；`check_all.ps1` 全绿；8765 重启后 HTTP `/api/ask` 复核规则说明与带数值判定题。


## N106

**目标**：补计算类问题的「怎么算」出口——「通行能力怎么算」被误当容量缺值题、单位换算/同单位求和/最小延误回 `clarify/compute/unbound`、单线延误回 `refuse/signature`、 「每小时能力怎么算」漏词（D-121）。

**改动**：
- 新增 `src/tfm/modes/calc_rules.py`：中英窄词表 `CUES_ZH`/`CUES_EN`、`looks_formula_zh`/`looks_formula_en`、`formula_zh`/`formula_en`；逐类给出九种已登记确定性算式（行程时间、平均速度、每小时能力、通行能力与需求比、速度单位换算、时间单位换算核对、同单位求和、区间重叠、单线顺序占用最小延误）及输入要求/可照抄示例；保留原有三条测试钉住的文案。
- `src/tfm/modes/meta.py`、`meta_en.py`：并入计算规则词表；`formula` 分支改调 `calc_rules`，删除本地 `_answer_formula`/`_formula_en`（`meta_en.py` 回落到 768 行）；补上原先漏掉的「每小时能力怎么算」「每小时能发几列怎么算」。
- `src/tfm/modes/capability.py`：判定/计算两节各加一行指路（「超速怎么判」「通行能力怎么算」）。
- `tools/web_template.html`：使用指南新增计算公式行，「问一句」新增「公式说明（怎么算）」芯片；重跑 `tools/export_web.py` 同步 `web/`。
- 新增 `tests/test_n106.py` 40 项；同步 `docs/N106_DESIGN.md`、`HANDOFF.md`（N106 行 + 限制 #92 + 基线）、`README.md`、`docs/MODULE_ROADMAP.md`。

**复核**：探针「通行能力怎么算 / 怎么算通行能力 / 单位换算怎么算 / 速度单位换算怎么算 / 同单位求和怎么算 / 单线延误怎么算 / 每小时能力怎么算 / 计算公式是什么」全部 `explain/meta/formula`；英文 `how do you calculate capacity vs demand` / `how to convert km/h to m/s` / `how is minimum delay calculated` / 原有 `What is the formula for travel time?` 同源；带数字七道计算题仍为 `explain/compute` 且附独立复算卡；「成本怎么算」不误接。

**测试结果**：全量 **3327 passed / 0 failed**（3287→3327）；`check_all.ps1` 全绿；8765 重启后 HTTP `/api/ask` 复核公式说明与带数字计算题。


## N107

**目标**：按用户要求用 90 位多角色模拟画像（10 教师/20 相关学生/20 无关/10 企业/30 其他）做第 11 轮真实网页试用（每人 3 问 = 270 轮）+ 27 项误操作纠正检查，并收口试用暴露的两处承接缺口（D-122）。

**改动/执行**：
- 第 11 轮采集：`outputs/trial11_plan.py` / `outputs/trial_round11_plan.json`（90 人问题集，较第 10 轮新增规则说明/公式说明/中英双语/四类判定/八类计算/澄清取消/跨题型/元信息转交诚信）；新增 `outputs/trial11_collector.py`（127.0.0.1:8767，`RESET=1` 才清空）；在内置浏览器 `http://127.0.0.1:8765/`「问一句」页签真实点击逐轮跑完 270 轮；`outputs/analyze_trial11.py` 生成 `outputs/trial11_matrix.md`。
- 修复前先跑 270 轮 + M01–M27，归档 `outputs/trial_round11_raw_pre_fix.jsonl` / `outputs/trial_round11_misops_raw_pre_fix.jsonl`。暴露：T08-3 单线延误计算后「为什么」答成 `clarify/followup`「没有上一问」；M08 等待 `window_fix` 时整句容量新问题被吞。
- 修复 N107① `src/tfm/nlu/followup.py`：`_TASK_CN` 增 `speed_convert`/`unit_convert`/`sum`/`milp_order`，`_REMEMBER_COMPUTE_TASKS = frozenset(_TASK_CN)`，`_compute_turn` 用该集合判断是否记住；`_unsupported` 对无参数可改的算式明确提示重写整句、「为什么」仍可问。
- 修复 N107② `src/tfm/serve/session.py`：新增 `_Session._complete_new_question(req, store)` 只读探针，仅当 `action=="explain"` 且 `verdict in ("ENTAILED","REFUTED","CONFLICT")` 时返回 True；`step()` 在 `self.clarify is not None` 时先探测，命中则清空 `clarify/pending/rejects` 并按新问题走主流程，否则照旧 `_supply()`。
- 新增 `tests/test_n107.py` 19 项（四类计算题 why、英文 why、改数说明与整句重写、跨题型；等待补格态完整新问题切题/正常补窗/乱答/取消/删车后切换/英文切题与补答）。
- 修复后整套 270 轮 + M01–M27 在真实网页重跑，结果落盘 `outputs/trial_round11_raw.jsonl`（270 行）与 `outputs/trial_round11_misops_raw.jsonl`（27 行）；新增 `docs/N107_DESIGN.md`、`docs/TRIAL_ROUND11_USERS.md`，同步 `HANDOFF.md`（N107 行 + 限制 #93 + 基线）、`README.md`、`docs/MODULE_ROADMAP.md`。

**复核**：修复后 270 轮 `signature 0/270`、无错误气泡、无缺动作；动作 `explain 222 / clarify 12 / refuse 36`；结论 `— 161 / ENTAILED 45 / REFUTED 19 / CONFLICT 3 / NOT_APPLICABLE 42`；模式 `meta 99 / definition 46 / — 43 / handoff 32 / compute 31 / capability 10 / bilingual 5 / integrity 4`；规则说明 17 轮、公式说明 14 轮；`followup` orphan 由 1→0；角色分布 explain/clarify/refuse：教师 30/0/0、学生 48/12/0、无关 45/0/15、企业 30/0/0、其他 69/0/21。27 项误操作均可预期/拒收/恢复：M08 等待态整句新问题直接 `explain/ENTAILED`，M25 单线延误计算后「为什么」复述上一问；M15（删车后只给一列窗的下句仍按补格拒收）、M21（公式问法混不完整英文容量数据回容量澄清 `signature`）、无车次纯数值超速问法（回缺主体澄清且文案不够精确）如实列为边界。

**测试结果**：`tests/test_n107.py` 19 passed；全量 **3346 passed / 0 failed**（3327→3346）；`check_all.ps1` `TOTAL=3346 FAIL=0 ERR=0`。

**遗留（如实）**：仍是画像模拟非真人、固定 90 人问题集；M15/M21 与无车次超速问法保留边界；修复后 M03/M04/M05 以缺车次超速句触发首轮澄清，但并发/新会话保护本身已验证；GitHub 远端 DNS 不可达，未 push。


## N108

**目标**：收口第 11 轮试用报告点名的三条遗留边界（D-123）：无车次超速问法文案含糊且不能只补车次、等待补格态收到不完整新问题被「没收」、流量题公式与中英混写数据掉进区段容量澄清。**不改判定规则、不猜值**。

**改动**：
- `src/tfm/nlu/retry.py`：`not reading.usable` 时，`reading.kind == "speed"` 且原路 `clarify` 走 `_ask()` 按类追问（原来只对 `refuse` 走）。
- `src/tfm/nlu/utterance.py`：`Reading.advice()` 的超速例句沿用已给的速度/限速与单位，不再固定 132/120。
- `src/tfm/llm/dialog.py`：`SUPPLIABLE` 增 `train`；`_sentence()` 增 `train` 分支（只接收车次 `T1` 形态，非法回 `bad_train`）；顺手压缩三处注释保持 800 行护栏恰好不超。
- `src/tfm/compile/compiler.py`：`_p_over_speed` 区分「有速度+限速但没车次」与「速度或限速缺失」。
- `src/tfm/serve/session.py`：新增 `_explicit_new_question(text)`（问号/吗 + 数字 + 判定窄词）；`_complete_new_question` 在「独立判出真值」之外，接受「探针 clarify 且是明显新问题」，命中即清空旧澄清态让新问题自己的澄清接手。
- `src/tfm/numeric/tasks.py:_p_capacity`：中文「通行能力/需求」同时出现，或带流量单位（`veh/h`/`vehicles/h`/`pcu/h`/`vph`/`辆/h`）的 `capacity`+`demand` 同时出现时解析数值；支持 `is/of/=/:/为/是` 等连接写法。
- `src/tfm/modes/bilingual.py:_tr_capacity_demand`：先解析两值，两值都在直接翻译成计算题（不再强制比较词）；只给一值时比较/`enough/sufficient/satisfied/meet` 线索才澄清；无数字仍交回公式说明或其他出口。
- 新增 `tests/test_n108.py` 32 项；同步 `docs/N108_DESIGN.md`、`HANDOFF.md`（N108 行 + 限制 #94 + 基线）、`README.md`、`docs/MODULE_ROADMAP.md`。

**复核**：`限速 80 跑 90 超速吗` → `clarify/unbound`，`clarify[0].slot="train"`，答 `T1` → `explain/REFUTED`（超限速差 10），再问「为什么」复述上一问；`限速 80 km/h，跑 90 km/h，超速吗` 例句保留 km/h；补 `80 km/h` 判 `〔没收〕` 保持等 `train`。M15 流程（带「占用」）：`ENTAILED` → 去掉 T2 等 `other_trains` → 重发单窗容量题不再 `〔没收〕`（新问题自己的澄清，仍等 `other_trains`）→ 「没有别的列车」`ENTAILED/partial_occupancy`；`T2 占用 [6,10) 行吗`、`没有别的列车`、`取消`、`为什么` 等不被误判成新问题。M21：`通行能力怎么算？capacity 1800 veh/h，demand 1950 veh/h` → `explain/REFUTED/compute` 数值 150、独立复算 2/2；`capacity 1800 veh/h, demand 1950 veh/h, is it enough?`、`... sufficient?`、`how do you compute capacity vs demand? capacity...` 均英文 compute `exceeds capacity 1800 by 150`；只给 capacity 仍 `clarify/bilingual`；`how do you calculate capacity vs demand` 仍 `meta/formula`；铁路区段容量题仍 `ENTAILED`。8765 重启后 HTTP `/api/ask` 复核以上三类全通过。

**测试结果**：`tests/test_n108.py` 32 passed；全量 **3378 passed / 0 failed**（3346→3378）；`check_all.ps1` 全绿；`dialog.py` 恰 800 行通过架构护栏。

**遗留（如实）**：`限速 80 超速吗`（既没车次也没自身速度）仍先追问车次，补 T1 后若缺速度继续澄清；新问题判别器是窄句式不是语义理解，太口语且不带问号的新问题可能先被没收（连拒两次自动当新问题）；M26 非澄清态「取消」仍 `signature`；英文 capacity vs demand 只覆盖登记单位/写法；`dialog.py` 已到 800 行上限，后续扩槽位需先拆分；GitHub 远端 DNS 不可达未 push。


## N109

**目标**：第 12 轮 90 人 ×3 问 + 31 项误操作真实网页试用（D-124）暴露的四处承接/提示收口：混写流量题后中文改需求接不上、计算题名义与单位矛盾被默默改口、冷笑话未进转交、网页等待槽位示例错位。**不改判定规则、不猜值**。

**改动**：
- `src/tfm/nlu/followup.py:_plan_compute`（`capacity_demand`）：替换失败时从上一问原话按大小写不敏感读出 `(?:通行能力|capacity)` 与 `(?:需求|demand)` 两值，重写中文规范句 `通行能力 {cv}，需求 {dv}，超出多少`，走同一数值管线与独立复算；读不到仍回原承接说明。
- `src/tfm/nlu/followup.py:_plan_compute`（距离/速度/时间）：解析出唯一可改量后，若文本点名了另一个参数类别（速度/距离/用时），返回 `compute_need` 明确说「你说改 X，但给的是某单位/取值，那是 Y」并给正确改法；未点名参数仍按单位认；最小间隔题「时间改成 3 小时呢」仍归最小间隔不误伤。
- `src/tfm/modes/handoff.py`：`chitchat.cues` 增 `冷笑话`、`讲个段子`、`说个段子`，仍只给转交交接单、不生成笑话。
- `tools/web_template.html`：新增 `askWaitEx` 十类槽位示例映射，等待提示按槽位显示（无映射只写「直接回这一格」）；重跑 `tools/export_web.py` 重导 `web/`。
- 新增 `tests/test_n109.py` 13 项；新增 `outputs/analyze_trial12.py` 与 `outputs/trial12_matrix.md`；报告 `docs/TRIAL_ROUND12_USERS.md`、设计 `docs/N109_DESIGN.md`；同步 `HANDOFF.md`（N109 行 + 限制 #95 + 基线 3391）、`README.md`、`docs/MODULE_ROADMAP.md`。

**复核**：第 12 轮修复前 270 轮 `explain 217 / clarify 17 / refuse 36`、`signature 1`（L04-3）；修复后 `explain 219 / clarify 15 / refuse 36`、`signature 0/270`，`ENTAILED 46 / REFUTED 23 / CONFLICT 3`。T02-2 `需求改成 2100 veh/h 呢` → `explain/REFUTED/compute` 数值 300，T02-3「为什么」复述 300；M31 同步收敛。M14-2 `距离改成 90 km/h 呢` → `clarify/followup` 明确矛盾，再 `速度改成 100 km/h 呢` → 72。L04-3 `讲个冷笑话` → `refuse/handoff`。等待提示 `train`→`（如 T1）`、`speed_unit`→`（如 km/h 或 m/s）`。31 项误操作中 M04（点可见等待按钮并保留新输入）、M06（芯片只填不发→发送→「接着问」自动补窗）采集脚本按真实界面修正后全部通过；M26 非澄清态「取消」仍 `signature`、M20 未带问号规则问法仍被补格拒收一次（保留边界）。8765 重启加载 N109 后在真实网页重跑整套 270 轮 + 31 项误操作。

**测试结果**：`tests/test_n109.py` 13 passed；全量 **3391 passed / 0 failed**（3378→3391）；`check_all.ps1` 全绿；`dialog.py` 保持 800 行护栏。

**遗留（如实）**：第 12 轮仍为固定画像脚本非真人；T05 教材泛指「某段」不被 `_section()` 认作区段名；S18-2 显式限速+无单位速度触发 `unit_ambiguous` 属安全拒判；M20 规则问法带数字不走规则说明、未带问号的写法可能被补格拒收一次；M26 非澄清态「取消」仍 `signature`；M07 英文词表外回应落 `en_unsupported`；M04 并发为同任务同步触发、非慢网压测；GitHub 远端 DNS 不可达未 push。

## N111 第 13 轮 90 人 + 41 项误操作收口（D-126）

**目标**：按 10 教师 / 20 相关学生 / 20 无关 / 10 企业 / 30 其他共 90 人 ×3 问重新出题，全部在内置浏览器真实网页 8765 逐轮点击，并做 41 项误操作（31 回归 + 10 新增）；逐项收口暴露的窄缺口，不改判定规则、不猜值。

**改动**：
- `src/tfm/nlu/followup.py`：新增 `_ADD_CUE` 支持「加 T3 占用 [8,12) 呢」与「加 T3 呢」漏窗追问；重叠改窗接收/保留「占用」；`_plan_speed` 支持「速度是/限速是」并同时替换两项；单线延误（`milp_order`）改单数返回明确承接提示；`_plan_compute` 不误伤其他计算任务。
- `src/tfm/serve/session.py`：改写被拒（`action=refuse`）时不再 `adopt` 覆盖上一问，`step()` 保留旧 `self.last`，反序窗拒答后改对仍承接。
- `src/tfm/numeric/tasks.py`：`_p_milp` 兼容无括号、无「时」、无逗号的口语写法（`T1 计划 0 进入占用 3，T2 计划 2 进入占用 2` → 数值 2）。
- `src/tfm/modes/followup_en.py`：`Convert ...` 开头的完整换算题在追问前返回 `None`，平均速度后换算不被当改数拒收。
- `src/tfm/compile/compiler.py`：`_p_occupy` 对含容量/间隔/重叠/超速判定词的句子让路，缺容量只问容量，不再误报缺占用窗。
- `src/tfm/nlu/retry.py`：`_ask` 按类澄清码改 `missing`，不再沿用 `signature`。
- `src/tfm/modes/meta.py`：问候词表补「早上好/上午好/下午好/晚上好/早安」。
- `src/tfm/check/core.py`：区段正则接受「DE 段」，缺窗澄清保留「DE 区段」。
- `src/tfm/modes/define.py`：新增 `_term_vs_predicate`，`capacity 是 Occupancy 吗` 输出术语「容量」与已登记谓词 `Occupancy`（元数 4、标准 absent 台账）的辨析；任一边查不到返回 `None`。
- `tests/test_n111.py` 新增 17 项；`docs/N111_DESIGN.md`、`docs/TRIAL_ROUND13_USERS.md` 新建；`HANDOFF.md`（N111 行 + 限制 #97 + 基线 3423）、`README.md`、`docs/MODULE_ROADMAP.md` 同步。

**真实网页复核**：修复前 270 轮 `signature 2/270`、`explain 213 / clarify 19 / refuse 38`；最终以 N111 代码重启 8765、8767 `RESET=1` 重跑 270 轮 + 41 项误操作：`signature 0/270`、`explain 222 / clarify 11 / refuse 37`、错误气泡 0；结论 `ENTAILED 47 / REFUTED 23 / CONFLICT 4 / NOT_APPLICABLE 41 / — 155`；模式 `meta 95 / definition 43 / handoff 32 / compute 32 / capability 10 / bilingual 5 / integrity 4 / followup 1 / — 48`。误操作 41 项全部符合预期：31 项回归通过；新增 M32 缺容量乱答后补对、M33 规则说明后取消、M34 单线延误改单数后完整重写、M35 反序窗拒答后改对、M36 加车漏窗先追问再补窗、M37 全角括号、M38 脚本标签不执行、M39 无上文为什么、M40 表情后恢复、M41 示例芯片改数提交。

**测试结果**：`tests/test_n111.py` 17 passed；全量 **3423 passed / 0 failed**（3406→3423）；`check_all.ps1` 全绿；重跑 `tools/export_web.py` 后 `web/data/meta.json` limits 96→97；`dialog.py` 仍 800 行护栏。

**遗留（如实）**：第 13 轮是固定画像脚本非真人、并发非慢网压测；M35 反序窗拒算不自动交换端点；M36 漏窗只追问不编时间；M40 表情按范围外拒答；英文整句中英对照；术语 vs 谓词只限已登记项；GitHub 远端 DNS 不可达未 push。

## N110 第 12 轮遗留三类边界收口（D-125）

**目标**：收口 `docs/TRIAL_ROUND12_USERS.md` 如实保留的三条边界——教材泛指区段「某段」、带数字的纯规则问法、非澄清态「取消」。**不改判定规则、不猜值**。

**改动**：
- `src/tfm/nlu/utterance.py`：新增 `_GENERIC_SECTION_RE` 与占位名 `Section_未命名`，`_section()` 在具体字母区段均未命中时识别「某段/该区段/这一段/本段/那区间」等泛指；新增 `_show_section()` 把占位名显示为 `X`（不冒充 BC/DE），`Reading.canonical()`、`advice()`、`slots_of()` 统一使用，缺字段追问用「该区段」。
- `src/tfm/nlu/retry.py:_ask()`：泛指区段追问抬头显示「（该区段）」，不露「未命名 / Section_」。
- `src/tfm/modes/meta.py`：新增 `_looks_rule_howto()`，仅当同时含数字、含规则问法词、不含判定问法标记（吗/？/是否/行吗/空格等）、不含 `T\d+` 或连续英文字母、且 `judge_rules.topic_zh()` 命中时，放行带数字规则问法；`looks_meta()` 数字护栏允许 `claim or howto` 并提前返回 True，使其走规则说明分支。
- `src/tfm/serve/session.py`：新增 `_is_cancel()` 统一中英文放弃词；`_supply()` 复用；`step()` 在非澄清态收到取消词时返回提示（中文「现在没有待补的格。有完整问题请直接问。」；英文「There is nothing pending to cancel. Ask a new question in full.」），`action=clarify`、`mode=followup`、`verdict=None`、`waiting=None`；等待态取消仍放弃补格。
- `tests/test_n105.py` 原 `looks_meta("最小间隔 3 分钟怎么判") is False` 断言改为注释说明；新增 `tests/test_n110.py` 15 项；设计 `docs/N110_DESIGN.md`；同步 `HANDOFF.md`（N110 行 + 限制 #96 + 基线 3406）、`README.md`、`docs/MODULE_ROADMAP.md`。

**复核**：直接探针与 8765 真实网页（重启加载 N110）9 轮全部符合预期：`某段最小间隔 4 分钟…` → `explain/REFUTED`（规范句 `X 区段…`），接 `间隔改成 5 分钟呢` → `explain/REFUTED`（要求间隔 5）；等待态 `最小间隔 3 分钟怎么判`、`容量 2 怎么判` 均 `explain/meta` 规则说明；规则说明后 `取消` → 「现在没有待补的格。」，随后完整容量题仍 `explain/ENTAILED`；`某段的容量是多少？` → `clarify`，抬头「（该区段）」，全文无「未命名 / Section_」。证据 `outputs/n110_web_checks.json`。

**测试结果**：`tests/test_n110.py` 15 passed；全量 **3406 passed / 0 failed**（3391→3406）；`check_all.ps1` 全绿；重跑 `tools/export_web.py` 后 `web/data/meta.json` limits 95→96；`dialog.py` 保持 800 行护栏。

**遗留（如实）**：M07 英文词表外回应落 `en_unsupported`（连拒两次自动当新问题，既有设计）；S18-2 `unit_ambiguous` 为安全拒判；M04 并行为同任务同步触发、非慢网压测；第 12 轮仍为固定画像脚本非真人实验；GitHub 远端 DNS 不可达未 push。

## N112 简写占用窗与反序拒答自查收口（D-127）

**目标**：继续对「用户明明写了却被告知没写」「拒答只有一句空话」两类风险做自查，收口两处窄缺口，不改判定规则、不猜值。

**改动**：
- `src/tfm/nlu/retry.py`：在 `clarify → clarify` 分支新增窄条件——中文整句原追问包含「还没有任何占用窗」且同义归一已读出窗（`reading.windows` 非空）时，改用规范化追问（如「只看到 T1 一条占用窗，判不了最小间隔」）；`retry()` 增加 `shorthand_windows: bool = True` 开关。
- `src/tfm/explain/answer.py`：`answer()` 增加内部参数 `shorthand_windows: bool = True` 并透传给 `_nlu_retry`（`dialog.py` 行数护栏不变）。
- `src/tfm/modes/bilingual.py`：英文入口 `answer_english` 调 `_answer` 时传 `shorthand_windows=False`，保持英文单窗原澄清与等待槽位，不混入中文规范追问。
- `src/tfm/explain/policy.py`：`CODE_POLICY` 新增 `reversed → ("refuse", "占用窗的止点早于起点（写反了）：坏窗不参与计算，请把端点改成「起 < 止」再重算")`，`PRECEDENCE` 加入 `reversed`；`tests/test_explain.py` 的检查层独有码显式集合同步加 `reversed`。
- `src/tfm/explain/render.py`：提取 `_NUMERIC_TASK_ZH` 与 `task_zh()`，供 `render_numeric` 标题与数值拒答共用。
- `src/tfm/explain/numeric_route.py`：数值拒答 `render_refusal(..., what=task_zh(res.task))`，`reversed` 现在输出「本次不作答（占用窗是否重叠）：占用窗的止点早于起点（写反了）……」。
- `tests/test_n112.py` 新增 11 项；`docs/N112_DESIGN.md` 新建；`HANDOFF.md`（N112 行 + 限制 #98 + 基线 3434）、`README.md`（N112 要点 + 测试数 3434）、`docs/MODULE_ROADMAP.md`（N112 行）同步。

**测试结果**：`tests/test_n112.py` 11 passed；全量 **3434 passed / 0 failed**（3423→3434）；`check_all.ps1` 全绿；重跑 `tools/export_web.py` 后 `web/data/meta.json` limits 97→98。

**真实网页复核**：N112 代码重启 8765 后在内置浏览器「问一句」页签逐轮点击：单条简写窗间隔/容量题均先 `clarify`（「只看到 T1 一条占用窗」）并在补第二条窗后分别 `explain/ENTAILED`、`explain/CONFLICT`；重叠题反序 `[12,8)` 拒答明确显示「占用窗是否重叠：止点早于起点（写反了）……起 < 止」，改对 `[8,12)` 后 `explain/REFUTED`（数值 0，端点相接不算重叠）。

**遗留（如实）**：简写窗修复仅限同义归一已能读出的中文整句（完全无括号口语仍走原澄清、不猜）；英文入口保持原单窗英文澄清与槽位、英文整句仍中英对照；`reversed` 仍拒绝计算、只补理由与改法（起 < 止），不自动交换端点；未登记数值任务名 `task_zh()` 原样返回；第 13 轮画像模拟、非慢网压测、GitHub 未 push 等边界保持。
## N113 第 14 轮 90 人 + 37 项误操作收口（D-128）

围绕第 14 轮真实网页 270 轮记录暴露的 8 处窄缺口收口：① `check/reachability.py` 拓扑边清单补 `→`/`->` 箭头；② `nlu/followup.py` / `serve/session.py` / `nlu/utterance.py` 等待态带车次简写窗 `T2 [5,8)` 可补入，无车次仍拒；③ `modes/meta.py`、`capability.py`、英文 `separation` 规则、告别 `回头见`、成本转交 `省钱` 等词表补口。

- 新增 `tests/test_n113.py` 15 项；`docs/N113_DESIGN.md` 新建；`HANDOFF.md`、`README.md`、`docs/MODULE_ROADMAP.md` 同步。
- `outputs/analyze_trial14.py` 核对 270 轮：`sig_rounds=0 sig_users=0 err=0 bad=0 misops=37`；`outputs/trial_round14_misops_raw.jsonl` 37 行完整快照（M01–M37）。

## N114 底层资料库 + 分支小模型 + 四段流程（D-129）

- **资料抽取**：新建 `tools/extract_materials.py`，4 份 docx 用 python-docx、5 份标准 PDF 用 MinerU（`--model pipeline`）转 Markdown 后切块；产出 `data/materials/chunks.jsonl`（1888 段）与 `sources.json`（9 来源、623,477 字）。
- **资料问答**：新建 `src/tfm/knowledge/materials.py`（纯本地 n-gram/别名/来源过滤/定义加权/硬门检索）与 `src/tfm/modes/material.py`（逐字原文摘录，A 级，`material_hit`）；接入 `explain/answer.py` 显式资料入口与释义未收录后的严格回落；`contract.py` 加对应 caveat。
- **分支小模型**：新建 `src/tfm/modes/branches.py`（`auto/judge/calc/info/meta/en`、`try_branch`、`model_info_from_trace`、`answer_with_model`）；`Request.model`、`handler`、`session` 全链路传递；分支不成品一律回退完整管线，诚信边界优先；`answer.py` 拆出分支包装并压到 800 行护栏内。
- **四段流程与 HTTP**：新建 `src/tfm/serve/pipeline.py`（只装配同一份响应为四段，判定题展示 `Occupancy(...)` 等 TSRL 事实/计算题展示公式/资料题展示检索词/非判定题如实标非正式）；`serve/http.py` 新增 `/api/materials`、`/data/materials.json`，`/api/ask` 在 `explain:true` 时外层附加 `pipeline`（`response` 仍 15 字段）。
- **网页与导出**：`tools/web_template.html` 首屏改为搜索框 + 分支卡片 + 示例芯片，回答展示四段流程；新增「资料库」页签与静态回落检索；`tools/export_web.py` 导出独立 `web/data/materials.json` 与精简 `materials_meta.json`，`web/index.html` 约317KB。
- **测试与复核**：新增 `tests/test_n114.py` 18 项；全量 3467 项通过；8765 真实 HTTP 复核 `/api/ask`（带 model/explain）、`/api/materials`、`/api/health`；内置浏览器真实页面验证判定小模型直通与四段流程、资料库检索命中。
- 文档：`docs/N114_DESIGN.md` 新建；`HANDOFF.md`（N113/N114 行 + 限制 #99/#100 + 基线 3467）、`README.md`、`docs/MODULE_ROADMAP.md` 同步。

## N115 第 15 轮 50 人多角色 + 30 项误操作实测（D-130）

- **采集方式**：`outputs/trial15_collect.py` 为 10 名教师、10 名相关学生、10 名无关人士、10 名企业用户和 10 名其他角色各建立独立 session，每用户 3 轮共 150 个真实 HTTP 请求；另跑 30 项空输入、坏 facts、反序窗、错误分支、XSS/SQL 样式、伪造条款、提示注入、实时控制、会话隔离与恢复用例。原始结果写入 `outputs/trial_round15_users_raw.jsonl`、`trial_round15_misops_raw.jsonl` 与 `trial_round15_summary.json`。
- **最终分布**：用户轮 `explain=102 / clarify=15 / refuse=33`，模式包含 `meta=46`、`handoff=25`、`definition=15`、`material=13`、`compute=10`、`bilingual=5`、`followup=3`、`integrity=3`、`capability=3`；用户轮 HTTP 传输异常为 0。30 项误操作中 M01/M03 为预期坏输入信封，其余均有澄清、拒答、转交、回退或恢复路径。
- **代码收口**：新增 `modes/product_faq.py` 回答 API、分支模型、会话 TTL、资料库、离线部署、本地存储、双语、追溯与反编造等产品问题；`nlu/utterance.py` 支持 `BC 容量 2` 这类省略“区段”的区段码并复用既有规范句，未放宽 `check/core.py` 占用窗正则；`numeric/tasks.py` 支持前置需求值、裸能力标签、饱和度复算和 `120 km / 80 km/h` 行程时间语序；`integrity.py` 增提示注入越权与伪造 T/ITS 条款识别；`handoff.py` 将设备控制并入既有实时族并补选址、成本、医疗、执法、绘图等无关需求 cue，保持中英 10 族契约；`serve/session.py` 只让完整安全/资料/元信息/释义/具体外部能力请求切断等待槽位，闲聊乱答仍按 N85 纠正。
- **测试与文档**：新增 `tests/test_n115.py` 36 个测试节点；`check_all.ps1` 最终 `TOTAL=3503 FAIL=0 ERR=0`，54 个示例全部通过。`docs/N115_DESIGN.md` 新建，`HANDOFF.md`（N115 行 + 限制 #101）、`README.md`、`docs/MODULE_ROADMAP.md` 同步。
- **遗留**：完整结论后的局部改窗/换车 revision、拓扑多轮边集与有向反向继承、英文自由多轮仍需结构化场景快照专题；本轮不通过放宽关键词或接入外部生成模型掩盖这些边界。

## N116 完整结论后的局部 revision（D-131）

- **问题复现**：从 `outputs/trial_round15_users_raw.jsonl` 取回 T02/T08 原始上下文：T02 在间隔结论后问“如果 T2 是 [2,8) 呢”落 `signature`；T08 在容量结论后插入“最小间隔规则是什么”，再问“T3 改成 [9,12) 后呢”时会话已丢失判定场景。
- **结构化改窗**：新增 `src/tfm/nlu/scene_edit.py`，集中放置命名窗改写正则、区间格式化、按车次替换和显式改写判别；`nlu/followup.py` 接入 `set_window` 计划，只替换目标车次窗，区段、阈值、其他窗和判定问句尾保持不变，再交回原检查器。
- **场景快照**：`serve/session.py` 新增 `scene` 与 `_remember_turn()`；`last` 仍表示最近一轮，`scene` 保存最近带规范句/计算任务的完整场景。术语、资料、FAQ 等轮次不会清空 `scene`，但只有显式 revision 才允许回退，避免普通闲聊或裸补格被误接到旧题。
- **纠正机制**：反序改写进入 `window_fix` 后，下一句“T2 改成 [2,8)”会作为修正 revision 放弃旧坏合并句并重放；裸窗 `T2 [2,8)` 仍走原补格路径。原场景不存在的 `T9 改成 ...` 不静默追加，而要求用户确认车次或明确新增。
- **双语**：`modes/followup_en.py` 允许 `T2 is [2,8)` 连接形式，支持 `What if T2 is [2,8)?`。
- **测试与文档**：新增 `tests/test_n116.py` 5 项；全量 pytest 与 `check_all.ps1` 结果归档到 `outputs/`；`docs/N116_DESIGN.md` 新建，`README.md`、`HANDOFF.md`、`docs/MODULE_ROADMAP.md` 同步。
- **遗留**：拓扑边集合增量/有向反向继承、字段级场景 diff 卡片、英文自由多轮仍未完成，已在 HANDOFF #101/#102 留账。

## N122 GitHub 云端账号登录、预置管理员与注册审核后台（D-132）

- **背景**：N120 的本机账密登录允许页面里“注册并登录”，账号只在本机 `users.json`，与 `confidentLYH/tfm-kb` 的 GitHub 云端内容无关；走查截图显示 `1436779982@qq.com` 登录报 `[invalid_credentials]`，因为当时没有任何预置账号，也未绑定 GitHub 身份。
- **账号模型**：`src/tfm/serve/auth.py` 重写为 `AccountStore`（保留 `AuthStore` 别名）：登录 = GitHub 用户名（或管理员别名 `1436779982@qq.com`）+ GitHub PAT，向 `api.github.com/user` 校验后必须与账号绑定 `github` 一致；预置管理员 `confidentLYH`（role=owner，approved，别名 `1436779982@qq.com`，PBKDF2 只存哈希于 gitignored 的 `data/auth/accounts.json`）；本机密码仅对既有账号有效，`POST /api/auth/register` 只接受 GitHub PAT，不能本地密码注册。
- **注册审核**：公开注册默认 `closed`；owner 可经网页“管理员 · 注册审核”面板或 CLI `open-registration/registrations/approve/reject/inbox` 管理；开放后新用户申请写入 `accounts.json` 的 `registrations`（`reg-...`）并逐条追加 `data/auth/admin_inbox.jsonl`（`registration_submitted/approved/rejected`，配 `TFM_ADMIN_WEBHOOK`/`webhook_url` 尽力外发）；重复申请幂等；待审核令牌只能调 `/api/auth/status`，业务接口 403 `pending_approval`，被拒 403 `registration_rejected`，通过后旧令牌立即可用。
- **云端读取**：`src/tfm/serve/cloud.py` 的 `connect()` 记录线上清单的路径→sha256 白名单；新增 `fetch_file()` 与 `GET /api/cloud/file?path=`（仅清单登记文件、拒 `..`、≤512KB、sha256 对账，JSON ≤256KB 解析进 `json`）；`contract()` 升 N122，新增 `/api/admin/registrations*`、`/api/admin/registration-policy`、`/api/admin/notifications` 端点；服务版本串 `tfm-local/3`。
- **本机接口**：`src/tfm/serve/http.py` 新增 `server_token_provider=resolve_local_github_token`（`TFM_GITHUB_TOKEN` → `gh auth token`），管理员用别名 + 本机密码登录时自动连接云端（失败不阻断登录）；`/api/auth/status` 增加 `role/account_status/registration_mode/owner/pending_registrations/cloud`。
- **前端与走查修复**：`tools/web_template.html` 登录门改为“登录 GitHub 云端账号”（预填 `confidentLYH`、注册按钮默认禁用、动态策略说明）；云端卡片新增“读取云端文件 data/meta.json 并对账”；新增仅 owner 可见的管理员审核面板。PIP Chrome 走查发现管理员登录后 `#adminBox` 不显示（初版只在页面初始化调用一次 `adminLoad()`，当时 `authRole` 还未写回）——改为 `authRefresh` 已登录分支与 `authSubmit` 成功分支按 owner 调 `adminLoad()`，退出时 `adminRender(null)` 隐藏，并补模板接线回归测试；重新导出 `web/index.html`（360.9 KB）、`web/api.json`（N122）通过 node 脚本语法检查。
- **验证**：`tests/test_n120_auth_cloud.py`、`tests/test_n121_kb_api.py` 同步 N122；新增 `tests/test_n122_github_account.py` 18 项；全量收集 3600 项通过。真实联调 `outputs/n122_live_check.txt` 11/11：未登录状态/owner 提示、别名 + 预置密码登录自动连真实 GitHub 云端（`confidentLYH`、9 份数据）、令牌/密码未回显、带令牌 `/api/ask` 判 `ENTAILED`、`/api/cloud/file?path=data/meta.json` 从真实 Pages 读 63995 字节且 sha256 与清单一致、GitHub 用户名 + 真实 PAT 登录成功、未知身份 403 `registration_closed`、本地密码注册 400 `github_token_required`、owner 读审核列表 200/待审核 0、未登录读管理员接口 401、登录态 status 正常。PIP Chrome 实测：错密码红字提示 → 别名+密码登录 → 云端自动连接 → 读取云端文件显示“sha256 对账通过”与 counts → 管理员面板开放/关闭公开注册切换 → 退出后回到登录门且管理员面板隐藏。
- **预置运行态（仅本机）**：`data/auth/accounts.json` 已含 `confidentLYH`（owner/approved、别名 `1436779982@qq.com`、PBKDF2 哈希、无明文）；初始本机密码只在交付对话告知，不写仓库。限制见 HANDOFF 第 103 条。

## N123 云端文件浏览、管理员通知中心与申请留言（D-133）

- **背景**：N122 交付后云端卡片只能读写死的 `data/meta.json`，管理员只能在环境变量里配 Webhook、看不到通知投递结果，注册申请也不能写留言；同时 `http.py` 因新增端点涨到 812 行触发 800 行 god-module 守卫。
- **云端多文件索引**：`src/tfm/serve/cloud.py` 连接时从 `manifest` 构建 `_file_index`（`{key, kind, path, bytes, rows, sha256}`，`data/meta.json` 固定第一，其余按 path 排序；`status()["manifest"]["files_index"]` 同步暴露）；新增 `files()` 返回副本（未连接抛 `CloudError("cloud_not_connected")`），`disconnect()` 清空；`contract()` 升 N123 并新增 `GET /api/cloud/files`。
- **Webhook 校验与投递状态**：`src/tfm/serve/auth.py` 的 `set_policy(webhook_url)` 只接受空串或 `http://`/`https://` 开头且 ≤300 字符，否则 `AuthError("bad_webhook")`→HTTP 400；默认发送器单独捕获 `urllib.error.HTTPError` 并把 `status` 写入 `delivery.webhook_status`（测试 `test_webhook_failure_does_not_block_registration` 抓出旧实现 HTTP 500 丢状态码，已修）；CLI 新增 `set-webhook <url|->`（`-`/`clear`/空 清除）与 `inbox --limit N`（clamp 1..200）。
- **架构拆分**：新建 `src/tfm/serve/admin_view.py`，承载 `CLOUD_HTTP_STATUS`、`cloud_files_payload`、`admin_registrations_payload`、`admin_policy_payload` 与 `handle_cloud_admin_get`（`/api/cloud/file`、`/api/cloud/files`、`/api/admin/registrations`、`/api/admin/registration-policy`、`/api/admin/notifications` 的 GET）；`http.py` 移除对应分支并保留 `_CLOUD_HTTP_STATUS` 别名，注册 `bad_webhook`→400、服务版本串 `tfm-local/4`，行数 812→736。
- **前端**：`tools/web_template.html` 登录门新增 `#authNote` 申请留言（开放注册时显示，注册提交 trim 后 ≤200 字 `note`，成功后清空）；云端卡片改为 `#cloudFileSel` 下拉（`cloudFilesPopulate` 从 `files_index` 生成含 KB/行数选项）+ `#cloudFileBtn` “读取所选云端文件并对账”+ `#cloudFileOut`（`cloudFilePreview` 用等宽滚动块展示 JSON 前 4000 字符，超出注明完整字节数，>256KB JSON 或非 JSON 只提示）；管理员面板新增 `#adminWebhook` 输入/保存/状态提示与 `#adminInbox` 最近 8 条通知（`adminNotifyRender` 显示类型、message、时间、Webhook 已送达/失败（HTTP x）/仅本机队列，并回填 Webhook 与通知方式）；恢复 `.cloud-actions` 规则，新增 `.cloud-box select,.cloud-actions select`、`.cf-pre`、`.adm-sub`、`.adm-web` 样式。
- **验证**：新增 `tests/test_n123_cloud_polish.py` 19 项（文件索引、`/api/cloud/files`、本地 `_Hook` 真实 HTTP 接收器的提交/幂等/通过/HTTP 500/端口关闭/注入 sender、管理员通知接口字段、CLI、模板与导出页接线）；`test_n120_auth_cloud.py`、`test_n121_kb_api.py`、`test_n122_github_account.py` 版本断言改 N123；全量 `pytest` 3619 passed / 0 failed / 0 errors，`check_all.ps1` TOTAL=3619 全过（9 个 bench runner + 54 个示例）；`python tools/export_web.py` 重新导出 `web/index.html`（370.0 KB）与 `web/api.json`（N123），node 语法检查 `SCRIPTS 2 OK true`。真实联调脚本 `outputs/n123_live_check.py` → `outputs/n123_live_check.txt` **17/17**（本机 8765 服务 + 真实 GitHub 云端：别名+密码登录 owner 自动连接；10 个云端文件 meta 第一；`data/meta.json` 65183 字节、`data/bench.json` 83149 字节 sha256_ok=true；`../secret.txt` 400 `file_not_allowed`；`ftp://` Webhook 400 `bad_webhook`；合法 URL 保存/清空；`notifications?limit=abc/0/5000` 边界；注销）。PIP Chrome 走查：关闭注册无留言框 → 别名密码登录显示管理员 → 展开云端卡片显示已连接/9 份数据/10 份可对账、下拉选 `api.json` 读取显示“sha256 对账通过”与 JSON 预览 → 非法 Webhook 显示中文错误、合法保存显示“Webhook 已配置”、清空回“仅本机通知队列” → 开放注册后登录门出现留言框与“申请注册（提交审核）”，用本机密码申请被拒并提示 `github_token_required` → 重新登录关闭注册、退出后回到“申请注册（未开放）”。
- **遗留**：真实网络下多 GitHub 账号的注册→审核→Webhook 端到端投递未能演练（只有单个 GitHub 账号），由单元测试覆盖；详见 HANDOFF 第 104 条与 `docs/N123_DESIGN.md`。
