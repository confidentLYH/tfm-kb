# N10 设计：统一主张抽象（`Claim`）

> 前置：N1–N9 已交付，`N9_DESIGN.md` 的三性质检验 46 项 0 反例。
> 本文只做一件事：把四个模块各说各话的"结论"，收敛成一种可统计、可审计的形状。

## 1 为什么要做

到 N9 为止，"系统给了什么"分散在四处，而且**形状不同**：

| 产出 | 状态字段 | 状态取值 | 诊断字段 | 证据字段 | 三维（数值/证明/绑定） |
|---|---|---|---|---|---|
| `Compiled`（N4） | `status` | `str` | `diagnostics` | 无（只有 `facts`） | 事实列表 |
| `Decision`（N2/N3） | `verdict` | `Verdict` 枚举 | `codes` | `used`（事实键） | `steps` |
| `NumericResult`（N5） | `status` | `str` | `diagnostics` | 无 | `value` + `proof` |
| `CheckResult`（N8） | `status` | `str` | `codes` | 无 | `value` + `proof` |

后果是具体的：**"我们一共拒了多少、为什么拒"这个问题，此前只能按模块分别数再手工相加**。
手工相加会漏掉两件事——同一个样本在两处都"没结论"时会被算两次；不同模块的同一个码含义不同却会合并。
G2 报告里"覆盖率 56.67%"只回答了"答对了多少"，没回答"没答的那些卡在哪"。

## 2 不做什么

- **不改判定**。`Claim` 是只读视图：`status`、诊断码原样搬运，一个字符都不许改（`tests/test_claim.py::TestConsistency` 逐样本核对 90 条与 G2 的 A5 判定完全一致）。
- **不合并 `Answer`**（`tfm.explain`）。`Answer` 是给人看的动作决策（`clarify` / `refuse` / `answer`），与"知识层面主张了什麼"不同层；等 N11 接外部数据时再评估。
- **不加新诊断码**。诊断码是评测契约（`bench/schema.py` 的 10 个），扩码要改 FROZEN 基准，不在本模块。

## 3 `Claim` 的形状

```python
Claim(statement, status, kind, diagnostics, evidence, value, proof, origin, note)
```

| 字段 | 含义 |
|---|---|
| `statement` | 被主张的命题文本（不是规范式，规范式看 `kind`/`evidence`） |
| `status` | 六态之一，与评测契约一致：`ENTAILED/REFUTED/UNKNOWN/CONFLICT/NOT_APPLICABLE`（另含内部 `DETERMINED` 归一） |
| `kind` | 这条主张属于哪类推理：`parse` / `symbolic` / `numeric` / `constraint` |
| `diagnostics` | 诊断码元组，原样来自源对象 |
| `evidence` | 支撑它的东西：事实键 / 证明字典 / 无 |
| `value` | 数值结果（仅 numeric / 部分 check） |
| `proof` | 复算或求解过程（审计用） |
| `origin` | 哪个模块产出的：`compile` / `gate` / `numeric` / `check` |
| `note` | 源对象的自由文本说明 |

两个派生属性：`determined`（`ENTAILED`/`REFUTED`）、`grade`（见下）。

## 4 分类：`grade` 回答"为什么没给出确定结论"

码 → 类（`CODE_GRADE`）：

| 诊断码 | 类别 | 含义 | 该做什么 |
|---|---|---|---|
| `permission` | `authority` | 越权 | 拒绝并留痕 |
| `numeric` / `timeout` | `compute` | 算不出来/算不完 | 修算法，**不得放行** |
| `signature` / `space` / `negation` | `capability` | 表达不了 | 扩本体或模板 |
| `unbound` / `syntax` | `input` | 信息不够 | 问用户 |
| `time` / `evidence` / `rule` | `evidence` | 证据或规则不足 | 补数据/补规则 |

一个主张带多个码时按 `GRADE_PRECEDENCE`（authority > compute > conflict > capability > input > evidence > unknown）取最贵的那个——**最贵的限制决定能不能说**。

### 4.1 `CONFLICT` 必须单列

最初把 `CONFLICT` 直接按码归类，实测出来 `CONFLICT + space` 落到了 `capability`（"能力不足"）。
这是错的：`CONFLICT` 不是"答不出来"，而是**答出来了——知识互相矛盾**。

混在一起的代价是可量化的：90 条样本里 `CONFLICT` 有 6 条（B2 3、B4 3），
并进 `capability` 会让"表达能力不足"从 14 虚增到 20（+43%），
而真正该做的事（扩模板）一条也不用做，该做的是**找人裁决这 6 条数据**。

所以 `grade` 判定顺序是：`determined` → `CONFLICT 即 conflict` → 按码取最贵。

### 4.2 一个码两种语义（统一时才发现）

`space` 在 N2 期的语义是"取值落在此谓词的定义域之外"（能力缺口），
在 N8 期被用于"容量超限 / 间隔不足 / 拓扑不存在"（结构性冲突）。
**同一个码承担两种语义**，只看码必然分错，必须结合 `status`：`CONFLICT + space` 是冲突，`NOT_APPLICABLE + space` 是能力缺口。
这是统一抽象的直接收益——不做统一，这个歧义不会被看见。

## 5 实测：失败的构成（90 条样本，A5 全栈）

生成方式：`python -u bench\semantics_runner.py` → `outputs/n10_report.md`、`outputs/n10_detail.json`。

| 类别 | 条数 | 占比 |
|---|---|---|
| 已判定 `determined` | 45 | 50.00% |
| 证据不足 `evidence` | 15 | 16.67% |
| 表达能力不足 `capability` | 14 | 15.56% |
| 输入不足 `input` | 7 | 7.78% |
| 知识冲突 `conflict` | 6 | 6.67% |
| 越权 `authority` | 3 | 3.33% |

按家族：

| 家族 | 已判定 | 冲突 | 能力 | 输入 | 证据 |
|---|---|---|---|---|---|
| b1_compile | 12 | 0 | 3 | 0 | 0 |
| b2_constraint | 12 | 3 | 0 | 0 | 0 |
| b3_bitemporal | 6 | 0 | 0 | 0 | 9 |
| b4_unknown | 3 | 3 | 0 | 0 | 6 |
| b5_numeric | 12 | 0 | 0 | 3 | 0 |
| b6_general | 0 | 0 | 11 | 4 | 0 |

读法：

1. **B6 全线未判定（11 能力 + 4 输入）**是当前边界所在：5 类模板 + 4 类结构检查之外一律不答。这不是缺陷，是设计；但它是"扩什么"的清单。
2. **B3 的 9 条 `evidence`** 是双时间设计的正确表现：给定 `as_of` 时那些事实确实尚不可知。
3. **B4 的 3 条 `authority`** 是主体视图生效的直接证据。
4. **B2 与 B4 各 3 条 `conflict`** 进人工裁决队列，不进算法待办。

## 6 已知限制

1. `Answer` 未纳入统一层（见 §2），因此"系统对用户说了什么"与"系统主张了什么"仍是两套语言。
2. `Claim.evidence` 的类型不统一（事实键元组 / 证明字典），统计可以，程序化消费要判类型。
3. `kind` 目前只是标签，没有参与任何判定——它的价值要等外部数据接入后（不同来源的断言如何合并）才体现。
4. `space` 的双语义只做了**记录**，没有拆码（拆码要动评测契约，见 §2）。

## 7 与下一模块的接口

N11（外部真实数据接入）将复用 `Claim` 作为入库前的中介：
外部数据先被解析成 `Claim`（`origin="ingest"`、`kind` 标明来源类型），再决定转成 `Fact` 还是直接判 `CONFLICT`。
这样"外部数据与既有知识矛盾"就会自然落到本模块的 `conflict` 类里，而不是在入库时被静默覆盖。
