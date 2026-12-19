# MODULE_DEPENDENCIES — 模块划分与依赖关系

- 文档版本：v1.0（P0 交付）
- 日期：2026-12-17
- 用途：确定模块边界、依赖方向、跨模块接口契约、集成顺序。**依赖图必须先于代码存在**，否则后期重构成本不可控。

---

## 1. 模块清单

命名规则：`Mxx` 为稳定编号（永不复用）；代码路径为 `src/tfm/<包>/`；`阶段` 指首次实现的 P 阶段。

| 编号 | 名称 | 代码路径 | 职责（一句话） | 阶段 |
|---|---|---|---|---|
| **M01** | 词法分析 | `tsrl/lexer.py` | 源码 → Token 流，保留行列；诊断可定位 | P1 |
| **M02** | 语法分析 | `tsrl/parser.py` | Token 流 → AST（语句/项/表达式），产出诊断而非异常崩溃 | P1 |
| **M03** | 静态语义检查 | `tsrl/semantics.py` | AST → TypedAST：谓词登记、元数、类型、值域、规则头变量绑定 | P1 |
| **M04** | 术语库 | `tsrl/ontology.py` | TBox：类型、继承、签名、单位；由 `.tsrl` 类构造编译而来 | P1 |
| **M05** | 事实库 | `knowledge/store.py` | ABox：三区（candidate/verified/rule）+ 四时间 + 证据 + 版本 | P2 |
| **M06** | 规则库 | `knowledge/rules.py` | 规则五要素、优先级、类别、版本化、启停 | P2 |
| **M07** | 推理引擎 | `reasoning/engine.py` | 前向闭包、反向证明、why-not、冲突检测与消解、增量更新 | P2 |
| **M08** | 世界模型内核 | `tswm/core.py` | `M`、`s`、`Inv`、`A/E`、`Pre`、`Adm`、`T`、`Proj` 的形式化实现 | P3 |
| **M09** | 主体认知 | `tswm/subject.py` | 主体知识视图、能力边界、"何时知道"判定 | P3 |
| **M10** | 推演与因果 | `tswm/projection.py` | 轨迹/因果边、反事实、规划接口 | P3.5 |
| **M11** | 语言模型适配 | `llm/adapter.py` | NL↔TSRL、受约束解码、修复循环、无 API 降级 | P4 |
| **M12** | 多模态抽取 | `multimodal/adapter.py` | 图像/视频/轨迹 → 候选事实（带证据定位） | P4.5 |
| **M13** | 语义→数学模型 | `optimization/model.py` | 目标/约束生成、求解器抽象、解回写、独立复算 | P5 |
| **M14** | 验证与审计 | `validation/` | V1–V7 验证器、裁决、审计台账、哈希链复核 | P2 起持续 |
| **M15** | 仿真执行 | `simulation/` | 场景、推进节奏、SUMO 桥、状态发布 | P6 |
| **M16** | 交互与呈现 | `visualization/` | 路网、状态演化、推理链、对比、导出 | P7 |
| **M17** | 基准与实验 | `experiments/` | 消融、指标、复现脚本 | P8 |

> `common/`（配置、ID、时间、IO、日志、随机源）不是模块，是所有模块的公共底座，不含业务语义。

---

## 2. 依赖 DAG

```mermaid
graph TD
  common[common 基础设施]

  M01[M01 词法] --> M02[M02 语法]
  M02 --> M03[M03 静态语义]
  M04[M04 术语库] --> M03
  M03 --> M05[M05 事实库]
  M03 --> M06[M06 规则库]
  M05 --> M07[M07 推理]
  M06 --> M07
  M07 --> M08[M08 世界模型内核]
  M04 --> M08
  M05 --> M08
  M08 --> M09[M09 主体认知]
  M09 --> M10[M10 推演与因果]
  M03 --> M11[M11 语言模型适配]
  M11 --> M12[M12 多模态]
  M08 --> M13[M13 优化建模]
  M07 --> M13
  M03 --> M14[M14 验证与审计]
  M05 --> M14
  M07 --> M14
  M08 --> M14
  M13 --> M14
  M10 --> M15[M15 仿真执行]
  M14 --> M16[M16 呈现]
  M15 --> M16
  M14 --> M17[M17 基准实验]
  M15 --> M17

  common -.-> M01
  common -.-> M05
  common -.-> M08
  common -.-> M14
```

**读法要点**

- 语言层（M01–M04）是**唯一入口**：任何文本、任何模型输出，都必须先过 M01–M03 才能成为知识。
- M14（验证）**被谁都能调用，但不依赖任何上层**：它是横切能力，不是末端功能。
- M13（优化）依赖 M08 的状态语义与 M07 的结论，**不依赖** M15（仿真）——这样优化可以脱离仿真器单独测试。
- M16（呈现）是叶子节点：**没有任何模块可以依赖 M16**。

---

## 3. 分层依赖规则（P1 起由 CI 强制）

| 规则 | 内容 | 违规示例（禁止） |
|---|---|---|
| R1 | 上层可依赖下层；下层**不可**依赖上层 | `tsrl` import `llm` |
| R2 | 同级模块只允许单向依赖，且方向固定在 §2 的 DAG 中 | `reasoning` import `tswm` |
| R3 | `simulation` 不得被 `tswm`/`reasoning` 引用 | `tswm` 里读 SUMO 状态当世界状态 |
| R4 | `validation` 不得包含业务推理逻辑（只判定，不推断） | 在验证器里"顺手"补全缺失前提 |
| R5 | 任何模块不得直接读写 `candidate` 区以外的存储；跨区写入必须经 M14 发令牌 | `llm` 直接 `store.add(verified)` |
| R6 | 禁止 "utils 黑洞"：`common` 不出现任何交通领域语义 | `common/utils.py` 里写 `judge_congestion()` |

**实现方式**：`tests/test_architecture.py` 解析各包 `import` 图，与白名单比对；违规即测试失败。这条测试在 P1 第一批交付，不许后补。

---

## 4. 跨模块接口契约

以下为**边界接口**（设计级签名，不含实现）。字段语义见 `PROJECT_ARCHITECTURE.md` §6。签名一旦冻结，改动需走"接口变更"流程（记入 DEVELOPMENT_LOG + 通知下游模块负责人）。

### 4.1 M01/M02 → M03

```python
# tsrl.lexer
def tokenize(source: str, *, filename: str = "<input>") -> list[Token]

# tsrl.parser
def parse(tokens: list[Token], *, filename: str = "<input>") -> ParseResult
# ParseResult: statements: list[Statement]; diagnostics: list[Diagnostic]; ok: bool
```
**约束**：解析器**不抛业务异常**给外层，错误进 `diagnostics`；行/列必须指向原始源码。

### 4.2 M03 ⇄ M04

```python
# tsrl.ontology
class Ontology:
    def resolve(self, pred: str, arity: int) -> Signature | None
    def is_subtype(self, child: str, parent: str) -> bool
    def value_domain(self, typ: str) -> ValueDomain
    def load_class_file(self, path: Path) -> LoadReport   # 由 .tsrl class 构造编译

# tsrl.semantics
def check(statements: list[Statement], onto: Ontology) -> CheckResult
# CheckResult: typed: list[TypedStatement]; diagnostics: list[Diagnostic]; ok: bool
```

### 4.3 M03 → M05/M06

```python
def to_facts(typed: list[TypedStatement], *, subject: str, zone: Zone,
             times: TimeStamp, evidence: list[EvidenceRecord]) -> list[Fact]

def to_rules(typed: list[TypedStatement], *, version: str) -> list[Rule]
```
**约束**：`to_facts` 必须拒绝未给 `evidence` 的 `verified` 写入（抛 `MissingEvidenceError`）。

### 4.4 M05 → M07

```python
class FactStore:
    def add(self, fact: Fact) -> WriteResult              # new / exists / conflict
    def match(self, pattern: Atom, *, as_of: float,
              subject: str) -> list[tuple[Binding, Fact]]  # 强制 as_of + subject
    def retract_source(self, source: str) -> int
    def snapshot(self, t: float) -> "FactStore"
```
**约束**：`match` 的 `as_of`/`subject` 为**必填**（架构 §8 的"谁何时知道"）。缺省即报错，不允许"默认全局视角"。

### 4.5 M07 → 上层

```python
def forward_chain(store: FactStore, rules: list[Rule], *, t: float) -> Closure
# Closure: derived: list[Fact]; firings: list[Firing]; conflicts: list[Conflict]

def explain(atom: Atom, closure: Closure, store: FactStore) -> ProofTree
def why_not(atom: Atom, closure: Closure, rules: list[Rule]) -> list[MissingPremise]
```

### 4.6 M08（世界模型）→ M09/M10/M13/M14

```python
class WorldModel:
    def context(self) -> WorldContext
    def state(self, t: float) -> State
    def invariants(self) -> list[Invariant]
    def check_invariants(self, s: State) -> list[Violation]
    def pre(self, a: Action, s: State) -> bool
    def admissible(self, s: State, subject: str) -> list[Action]
    def transition(self, s: State, a: Action | Event) -> set[State]   # 允许非确定
    def project(self, trace: Trace) -> Projection                     # 结论 → 支撑事实
```

**约束**：`transition` 返回**集合**（即使当前实现是单元素），因为标准与论文都需要保留非确定性空间；返回单值会在 P3.5 反事实推演时被迫改签名。

### 4.7 M14（验证）→ 全体

```python
class Validator(Protocol):
    vid: str            # "V1"…"V7"
    name: str
    def check(self, payload: ValidationInput) -> CheckResult

def validate(payload: ValidationInput, *, policy: Policy) -> ValidationReport
# ValidationReport: checks, verdict(VERIFIED/SUPPORTED/UNCERTAIN/REJECTED), hash
```
V1–V7 的职责分配见 `MODULE_ROADMAP.md` §4。

### 4.8 M11（学习引擎）→ M05

```python
class LLMAdapter(Protocol):
    def nl_to_tsrl(self, text: str, onto: Ontology, *, k: int = 3) -> list[Candidate]
    def tsrl_to_nl(self, stmts: list[Statement]) -> str
    def repair(self, text: str, diags: list[Diagnostic]) -> list[Candidate]
```
**硬约束**：返回值类型是 `Candidate`，**不是** `Fact`。适配器无权限访问 `FactStore` 的写入方法（用类型与依赖注入双重限制）。

### 4.9 M13（优化）

```python
class SolverBackend(Protocol):
    def solve(self, model: OptimizationModel, *, time_limit_s: float) -> RawSolution

def build_model(goal: Statement, facts: list[Fact], onto: Ontology) -> OptimizationModel
def recheck(model: OptimizationModel, sol: RawSolution) -> CheckResult   # 独立复算，不复用求解器内部逻辑
```

---

## 5. 集成顺序与三个可运行里程碑

**不允许"全部写完再集成"**。按下列顺序，每步都可独立运行、可演示、可测试。

| 里程碑 | 包含模块 | 可演示的能力 | 判定标准 |
|---|---|---|---|
| **K1 语言闭环** | M01–M04 + M14(V1–V3) | 任意 TSRL 文本 → AST → 类型检查 → 诊断；一致性测试集 C1–C7 通过 | 见审计 §8 门槛 |
| **K2 知识-推理闭环** | K1 + M05–M07 + M14(V4) | 事实 + 规则 → 结论 + 证明链 + why-not + 冲突冻结 | 每条结论可展开到事实；错误规则能被 why-not 定位 |
| **K3 世界模型闭环** | K2 + M08–M09 + M14(V5) | 状态 → 可采纳动作 → 转移 → 不变量检查 → 主体视角差异 | A1–A7 公理以测试形式落地；同一事件在不同主体视角下结论不同且可解释 |

之后：M10（P3.5 推演）、M11/M12（P4）、M13（P5）、M15（P6）、M16（P7）、M17（P8）。

**K3 之后才允许动可视化**。理由：先有语义再有界面，否则界面会反过来定义语义（这是上一版平台最大的教训之一）。

---

## 6. 变更影响矩阵（改一个模块，谁要回归）

| 被改模块 | 直接受影响 | 必须回归的测试 |
|---|---|---|
| M01/M02 | M03、所有依赖文本输入的功能 | C1–C5 全量 + 既有场景包解析 |
| M03/M04 | M05–M14（几乎所有） | C6–C7 + 全部集成测试 |
| M05 | M07、M08、M14 | 事实写入/冲突/快照一致性 |
| M06 | M07 | 规则优先级、冲突消解 |
| M07 | M08、M13、M14 | 证明链、why-not、冲突冻结 |
| M08 | M09、M10、M13、M14、M15 | 不变量、转移、投影 |
| M11 | 无（下游只接 `Candidate`） | 语言层回归 + 候选区隔离测试 |
| M13 | M14 | 复算一致性（独立求解器交叉验证） |
| M14 | 全部裁决字段 | 裁决一致性、哈希链复核 |
| M15 | M16、M17 | 场景回放确定性（同种子同哈希） |

---

## 7. 循环依赖风险与规避

| 潜在环 | 风险表现 | 规避设计 |
|---|---|---|
| M07 ↔ M08 | 推理需要世界状态，世界模型需要推理判前置条件 | **单向**：M08 只调用 M07 的 `forward_chain` 作为"闭包算子"，M07 不知道 `State` 的存在；状态由 M08 组装后传入 |
| M11 ↔ M03 | LLM 输出错 → 语义检查报错 → LLM 修复 → 再检查 | 修复循环**放在 M11 内部**（有限轮次），M03 只暴露纯函数 `check()`，不回调模型 |
| M14 ↔ M07 | 验证需要推理结论，推理想调用验证 | M14 单向调用 M07；M07 不得 import `validation`（R4） |
| M13 ↔ M08 | 优化需要状态预测，预测需要优化方案 | 用**两段式**：先由 M08 生成候选动作集，再由 M13 在其中选优；不存在互相调用 |
| M15 ↔ M08 | 仿真推进 ↔ 状态转移 | M15 只调用 `transition` 并持有 `State` 快照；`tswm` 不感知 M15（R3） |

---

## 8. 模块-文档-任务对照

| 模块 | 主要依据（E1） | 主要复用（E2/E3） | 交付文档 |
|---|---|---|---|
| M01–M04 | 0293.2 §5–§7；0293.1 §4 | `tsrl_platform/tsrl`、`core/ontology.py` | P1 设计说明 + 一致性测试报告 |
| M05–M07 | 0293.4 §6–§8 | `core/facts.py`、`core/inference.py`、`reasoning/tracer.py` | P2 设计说明 + 推理可解释性报告 |
| M08–M10 | TSWM 形式化定义 A1–A7、定理 1–4 | `core/knowledge.py`（AgentView） | P3 设计说明 + 公理测试报告 |
| M11–M12 | 手册 §2.3、§19.10 | 无 | P4 设计说明 + 消融基线 |
| M13 | 0293.4 §5（语义→模型）；手册 §12 | 无 | P5 设计说明 + 自动建模正确率 |
| M14 | 手册 §17；可信化框架 §6 | `core/audit.py`、`core/conformance.py` | 持续更新 |
| M15–M16 | 手册 §6、§14 | `simulation/`、`viz/` | P6/P7 |
| M17 | 手册 §18 | `experiments/` | P8 |
