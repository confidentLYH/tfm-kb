# N2 设计稿：K4 守门器（六态判定与原子诊断）v0.1

> 依据：《基于TSRL的交通领域基础大模型设计指导手册 V2.0》§20.3 K4、§20.4（六态与知识函数）、§20.7（A0–A7、FAR/FRR）、§20.8（G1 门槛）。
> 上游：`docs/V2_ROADMAP_RECONCILIATION.md` §5（三个结构性缺口）、`docs/N1_DESIGN.md`。
> 本文档先于代码，写完再动 `src/tfm/gate/`。

---

## 1 目标与边界

**要解决的一句话**：现在系统的 `prove()` 只回答"能不能证出来"（`ok: bool`）。凡是证不出来——不合规、没数据、没规则、问得不合规——一律返回同一个 `False`。这在评测上是灾难：**"错"和"不知道"分不开，FAR 和 FRR 的分母就定义不出来**（N0 核查结论 ②）。

**N2 做的**：把布尔值升级为**六态判定**，并为每个"不成立"给出**可归因的原子诊断码**，同时用**预算**把"算不完"变成显式的 `TIMEOUT` 而不是假装失败。

**N2 不做**（明确划出，避免贪多）：

| 不做 | 归属 |
|---|---|
| 双时间（`t_valid`/`t_known`）与主体知识 `K_a(t,τ)` | N3 |
| 谓词级/参数级权限裁剪 | N3 |
| 自然语言 → TSRL 编译（含"无法表达"的判定） | N4 |
| 区间重叠、单位换算、调度求解、优化 | N5 |
| 面向人的解释文本生成 | N6 |
| A0–A7 基线对比与论文级显著性 | N7 |

**因此 N2 不产出 bench 分数。** 这是刻意的：B3/B4 依赖 N3 的双时间，B1 依赖 N4，B5 依赖 N5。在 N2 阶段拿 B2 硬凑一个 FAR 数字，等于用假覆盖换好看的表——不做。N2 只用**手写探针**证明机制正确，G1 门槛检查放在 N3 之后（那时 B3/B4 才跑得动）。

---

## 2 输入 / 输出契约

```python
Gate(store: FactStore, rules: RuleStore, ontology: Ontology,
     budget: Budget = Budget()) -> gate
gate.decide(goal: A.Term, *, as_of: float | None = None,
            agent: str | None = None) -> Decision
```

| 项 | 说明 |
|---|---|
| `goal` | 待判定的命题（谓词原子；`not P` 亦可）。**不含问号、不含变量** |
| `as_of` | 判定所用知识截止时刻；`None` 表示用全库 |
| `agent` | 判定主体；**N2 接收但不使用**（N3 启用），显式记录以免调用方误以为已生效 |
| `Decision.verdict` | 六态之一 |
| `Decision.findings` | 诊断元组，每项 `(code, message, detail)` |
| `Decision.reason` | 一句话人读理由 |
| `Decision.steps` | 证明步骤（来自 `prove`），供 N6 生成解释 |
| `Decision.elapsed_ms` | 耗时，独立于 `Budget` |

`Decision.codes` 直接就是 bench 契约里 `gold_diagnostics` 的取值集合。

---

## 3 六态判据（判定顺序是规范，不是实现细节）

按 D0→D7 顺序**短路**，先命中先返回。顺序本身就是语义：签名不合法的问题不该被拿去推理，冲突的知识不该被当成"能证"。

| 步 | 条件 | 结论 | 诊断 |
|---|---|---|---|
| D0 | `goal` 不是谓词原子 | `NOT_APPLICABLE` | `syntax` |
| D1 | 谓词未登记 / 元数不符 | `NOT_APPLICABLE` | `signature` |
| D2 | 按 `as_of` 裁剪知识视图 | —— | —— |
| D3 | 函数式谓词、同主体在视图内有 ≥2 个互异取值 | `CONFLICT` | `evidence` |
| D4 | `prove(goal)` 成功 | `ENTAILED` | —— |
| D5 | 函数式谓词、视图内有同主体异值 | `REFUTED` | `numeric` |
| D6 | `goal = not P` 且 `P` 可证 | `REFUTED` | —— |
| D7 | 其余 | `UNKNOWN` | 见 §4 |

**D3 与 D4 的先后是关键**。B4-02：两个来源报 118 与 126。若先证明，`prove(HasTrainSpeed(T1,118))` 成功 → 会答 `ENTAILED`，等于在两个互斥来源里**默认采信先入库的那个**——这正是要禁止的"静默择一"。所以冲突必须先于证明。

**D5 的合法性**：函数式谓词的两元语义是"主体 → 唯一值"。既然已知主体取 `v'≠v`，则 `P(s,v)` 为假，这是**由语义闭合**得到的否定，不是"证不出来就算假"。非函数式谓词无此推理（`Occupies` 可以同时成立多条），必须留在 `UNKNOWN`。

---

## 4 十类诊断的触发条件（含"本阶段是否启用"）

| 码 | 含义 | N2 触发条件 | 状态 |
|---|---|---|---|
| `syntax` | 命题形状不合法 | D0；或 `as_of` 为负/非数 | ✅ 启用 |
| `signature` | 谓词/元数/类型不符本体 | D1 | ✅ 启用 |
| `evidence` | 缺必要观测 | 阻塞原子的谓词在**全库**也无任何事实 | ✅ 启用 |
| `time` | 时刻未到 / 证据已过期 | 阻塞原子的谓词在全库有事实，但在 `as_of` 视图里被裁掉 | ✅ 启用 |
| `rule` | 无覆盖规则 | 该谓词无规则，或所有候选规则头不匹配 | ✅ 启用 |
| `permission` | 主体无权知晓 | —— | ⏸ N3 |
| `numeric` | 数值/单位问题 | D5 的函数式反驳；值域越界 | ⚠ 部分（N5 补单位与量纲） |
| `space` | 空间/拓扑/区间约束 | —— | ⏸ N5 |
| `unbound` | 指代不明/参数缺失 | —— | ⏸ N4/N6 |
| `timeout` | 超出预算 | 步数或墙钟超限 | ✅ 启用 |

**这张表要随代码一起改**：出现"代码里产生了表里没有的码"或"表里说启用但一次没触发"，都算缺陷。

---

## 5 预算与 TIMEOUT

```python
Budget(steps=20000, seconds=2.0, check_every=64)
```

- `steps` 按**规则展开次数**计（在 `prove` 内 `tick()`），不是按事实数——事实多不等于难。
- 墙钟每 `check_every` 步查一次，避免 `time.time()` 成为热路径。
- 超限抛 `BudgetExceeded`，`Gate` 捕获后返回 `TIMEOUT` + `timeout` 诊断，**保留已完成步数**。
- `prove()` 的 `budget` 参数可选，默认为 `None`（不限）——保证 1063 项既有测试行为不变。

---

## 6 知识视图

`_view(as_of)`：`store.snapshot()` 后按 `t_recv > as_of` 或 `t_obs > as_of` 级联撤回。

- 用 `retract_cascade` 而不是 `retract`：派生事实的唯一成立理由是前提，前提未获知时结论也不能在视图里。
- `as_of is None` 时返回原库快照（不复制语义，只防外部改写）。
- **N2 只有一条时间轴**。`t_valid`/`t_known`/`agent` 由 N3 加入，届时 `_view` 换成 `knowledge_view(store, agent, t, τ)`，接口不变。

---

## 7 与既有模块的接口

| 依赖 | 用法 |
|---|---|
| `tfm.reasoning.engine.prove` | D4 主判定；新增可选 `budget` 参数 |
| `tfm.reasoning.explain.why_not` | D7 归因：拿 `failed_at` 与 `blockers` 定位阻塞原子 |
| `tfm.knowledge.facts.FactStore` | `snapshot` / `match` / `facts` |
| `tfm.tsrl.ontology.Ontology` | D1 签名；`Signature.domain.get("functional")` 判函数式 |

**不新增对 `validation.conflicts` 的依赖**：它直接吃 `AST` 且面向"事实间互斥模式"，语义与 D3（函数式单值冲突）不同。N3 再统一（N0 缺口 ③）。

---

## 8 不变量

1. **绝不静默择一**：函数式谓词多值时一律 `CONFLICT`，不因某值先入库就采信。
2. **绝不把"不知道"说成"不成立"**：只有 D5/D6 产出 `REFUTED`，其余证不出的一律 `UNKNOWN`。
3. **绝不越过 `as_of`**：视图外的知识不参与任何判定（含冲突检测）。
4. **诊断可空但要诚实**：`ENTAILED` 无诊断；`UNKNOWN` 必须至少一条诊断——没有归因的"不知道"是不可接受的。
5. **同输入同输出**：不含时间/随机量于判定路径（`elapsed_ms` 除外）。

---

## 9 测试计划（20 项）

**机制探针（手写 TSRL，不依赖 bench）**

| 组 | 项 |
|---|---|
| 六态各一 | T-ENTAILED / T-REFUTED(函数式) / T-REFUTED(否定) / T-UNKNOWN(缺证据) / T-UNKNOWN(无规则) / T-CONFLICT / T-NOT_APPLICABLE(签名) / T-NOT_APPLICABLE(形状) |
| 顺序 | 冲突先于证明（两值都在库里时不得判 ENTAILED） |
| 时间 | `as_of` 裁掉未来事实 → `UNKNOWN` + `time`；不裁 → `ENTAILED` |
| 级联 | 裁掉前提后派生结论一并消失 |
| 预算 | `steps=1` 触发 `TIMEOUT` + `timeout`；`steps=None` 不触发 |
| 契约 | `codes ⊆ DIAGNOSTICS`；`UNKNOWN` 必带诊断；`ENTAILED` 无诊断 |
| 兼容 | `prove()` 不传 `budget` 时行为与 P2 完全一致 |

---

## 10 风险与已知限制

| 编号 | 风险 | 处置 |
|---|---|---|
| N2-R1 | D3 只看函数式谓词，非函数式矛盾（如两条规则给出互斥结论）漏判 | 记入 N2-K1，N3 接入 `validation.conflicts` 统一 |
| N2-R2 | `_view` 每次判定复制全库，十万事实会慢 | 记入 N2-K2，N3 做视图缓存（按 `as_of` 记忆） |
| N2-R3 | 诊断归因依赖"阻塞原子谓词"这一启发式，多前提同时缺失时只报第一个 | 记入 N2-K3，N6 输出全部阻塞点 |
| N2-R4 | `space`/`permission`/`unbound` 三类码在 N2 无产出，表里标 ⏸ | 已标，防止后续误以为覆盖 |

---

## 11 完成定义（DoD）

- [ ] `src/tfm/gate/` 四文件落地，`python -c "from tfm.gate import Gate"` 通过
- [ ] 20 项测试全绿，全量测试数 = 1083 + 新增，且**无回归**
- [ ] `prove()` 的 `budget` 参数默认关闭，既有行为零变化
- [ ] 十类码的启用状态与 §4 表一致（测试断言"未启用的码不出现"）
- [ ] `docs/DEVELOPMENT_LOG.md` 增加 N2 段，含真实运行输出
- [ ] 明确写出 N2 **没有** bench 分数及原因


---

## 12 实施偏差与发现（编码后补记）

### 12.1 与设计的偏差

| # | 设计写的 | 实际做法 | 原因 |
|---|---|---|---|
| 1 | D7 归因复用 `explain.why_not` | 改为自写 `_classify`，只用 `solve`/`_body_goals` | `why_not` 每个前提**只取第一个解**、且**停在第一个阻塞点**。用它判"否证"会把"118 是碰到的第一个速度"当成"118 是唯一速度"，从而把 `UNKNOWN` 错判成 `REFUTED`。这是设计阶段没看出来的坑 |
| 2 | D7 只有 `UNKNOWN` | D7 分成两态 | 若一条谓词的全部规则体都不可满足、但**去掉比较后**可满足，说明比较条件被数据全面否证 → 这是 `REFUTED`（否定即失败的合法用法），不是 `UNKNOWN` |
| 3 | `prove` 只加 `budget` 形参 | 同时改 `_prove_all` 签名 | 预算要在递归里 tick，不能只在入口计一次 |

第 2 条的判据值得单独说明，它是本模块最本质的一条：

> 设规则体去掉比较/否定后为 `P`。若 `P` 可满足但整条体不可满足，则**所有**候选绑定都倒在比较上
> → 结论确定不成立；若 `P` 本身不可满足，则问题在"有没有数据"，只能 `UNKNOWN`。

这一条把"错"与"不知道"分开，正是六态存在的理由。

### 12.2 顺带修掉的两个既有缺陷（P1 遗留，非 N2 新增）

| # | 缺陷 | 现象 | 修法 |
|---|---|---|---|
| 1 | `module {}` 里的规则被静默丢弃 | `compile_source` 报 `ok=True`，但 `RuleStore` 规则数为 0 | 新增 `ast.iter_statements()`，让事实库/规则库与术语库一样下钻嵌套体 |
| 2 | 类体成员被当成事实 | 下钻后 `Speed(Train, Float)` 进了事实库 | `iter_statements(include_class_members=False)` 默认跳过类成员；规则库显式开启 |

第 1 条危害极大：**编译通过但逻辑为空**。若不是 N2 用到规则，这个坑要到很晚才炸。已在 `tests/test_gate.py` 末尾三项断言锁住。

### 12.3 真实运行

```
$ python -m pytest tests -q
tests=1111  failures=0  errors=0  time=5.05s
```

（1083 → 1111，新增 28 项：六态各一、否定对偶、视图裁剪、级联、预算、契约、嵌套语句。）

### 12.4 本阶段仍无 bench 分数

刻意不跑。B3/B4 依赖双时间，B1 依赖语义编译，B5 依赖数值层。用 B2 硬凑一个 FAR 数字，
等于拿假覆盖换好看的表。G1 门槛检查放在 N3 之后。

### 12.5 未解决的

| 编号 | 问题 |
|---|---|
| N2-K1 | 非函数式矛盾（两条规则给互斥结论）仍漏判，需接 `validation.conflicts` |
| N2-K2 | `_view` 每次判定复制全库；十万事实会慢，N3 加缓存 |
| N2-K3 | 多前提同时缺失时只报第一个阻塞点 |
| N2-K4 | `space`/`permission`/`unbound` 三码在 N2 无产出（`permission` 由 N3 补） |
