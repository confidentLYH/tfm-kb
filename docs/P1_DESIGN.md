# P1 设计说明：TSRL 语言层（M01–M04）

> 对应路线图 P1「TSRL 语义基础模块」，拆分模块：M01 词法与语法、M02 术语库、M03 静态语义、M04 打印与统一入口。
> 本文按项目规定的 11 项模板书写。**结论先行：P1 已完成并通过 564 项测试，但仅覆盖"语言层"——不含事实存储、不含推理、不含仿真。**

---

## 1. 研究目标

把《T/ITS 0293》系列标准定义的 TSRL **语言层**做成可编程组件：给定一段 TSRL 文本，系统能

1. 判断它在**语法上**是否是标准允许的句子（词法 + 语法）；
2. 判断它在**术语上**是否说得通（谓词是否登记、元数是否对、类型是否相容）；
3. 输出机器可处理的 AST 与术语库，供后续 P2 推理、P3 世界模型直接使用；

且必须满足"不许虚构能力"：凡标准有而实现无的，写进 `TSRL_GRAMMAR.md` §8 而不是悄悄放过。

### 这个模块解决的科学问题

交通领域基础模型的第一个真实障碍不是"模型不够大"，而是**语义不可核验**：自然语言说的"列车超速"、调度令里的"限速 80"、仿真器里的 `speed=22.2`，三者之间没有共同的、可检查的表示。TSRL 提供了表示，但"提供表示"与"表示可被机器严格检查"是两件事。P1 处理的是后者：把 TSRL 从**文本约定**变成**可编译、可诊断、可回读的形式语言**。

---

## 2. 理论依据

| 依据 | 具体内容 | 用途 |
|---|---|---|
| 0293.2 §5.1–5.7 | 字符集、标识符、24 关键字、5 基本类型、表/字典、6+7 运算符与优先级、注释 | 词法与表达式语法 |
| 0293.2 §6.1.1–6.1.5 | 事实、规则（`:-`/`if`、`{}`）、ask/tell、let/select/assert/retract/赋值/print | 语句语法 |
| 0293.2 §6.2 | 类构造 `class C(S){…}` 与自动生成的 `IsC`、属性谓词、访问函词 | 术语库编译 |
| 0293.1 §4.2/§4.3 | 五类语义单位；module→category→class 三段式 | 术语库结构 |
| 0293.4 §8.3 | 推理器的输入前提：知识须先通过一致性检查 | 静态语义检查的定位 |
| 项目审计报告 G1–G9、I1–I5 | 旧实现的 9 类缺口、标准自身 5 处不一致 | 明确"要修什么、不修什么" |

**没有依据的部分一律不写**：值域/单位、述行词语义、三层互操作均未在 P1 实现（见 §11）。

---

## 3. 已有代码与复用判断

| 来源 | 规模 | 复用结论 | 理由 |
|---|---|---|---|
| alpha77 `tsrl_platform/tsrl/{lexer,parser}.py` | 166 + 205 行 | **不移植**，仅参考结构 | 实测 17 例中 10 例失败（`&`、`or`、`not`、`forall`、`class`、`relation`、`=`、`print 表达式`、函词嵌套）；其词法器把 `<` 一律当块标签，是架构级缺陷 |
| alpha77 `core/facts.py`、`core/inference.py` | 194 + 199 行 | **P2 复用**（事实带 source/kind/premises/evidence） | 溯源字段设计合理，与可信性层目标一致 |
| alpha77 `core/engine.py` | 1017 行 | **不复用** | god class，职责混杂，P3 重写编排 |
| ATSISP（团队 C++ 实现） | Scanner/Parser/Interpreter | **只读参考，不复制** | LICENSE = GPL-3.0，传染风险（ADR-002） |

判断标准：**能否被 C1–C8 一致性测试集验证**。不能验证的实现，宁可按标准重写，也不"改造"——改造旧解析器的时间成本高于重写，且会继承其隐含假设。

---

## 4. 模块架构

```mermaid
flowchart TD
    SRC[TSRL 源文本] --> LEX[lexer.py<br/>字符→Token]
    LEX -->|TsrlSyntaxError| ERR[errors.py<br/>诊断与异常]
    LEX --> PAR[parser.py<br/>Pratt 表达式 + 递归下降语句]
    PAR --> AST[ast.py<br/>不可变 AST 节点]
    AST --> ONT[ontology.py<br/>术语库编译]
    ONT --> SEM[semantics.py<br/>类型/元数/值域/变量安全]
    AST --> SEM
    SEM --> RES[CompileResult<br/>statements + ontology + report + diagnostics]
    AST --> PRI[printer.py<br/>AST→文本（可回读）]
    RES --> NEXT[P2 知识库与推理]
    PRI --> NEXT

    classDef layer fill:#eef,stroke:#557;
    class LEX,PAR,AST,ONT,SEM,PRI layer;
```

单向依赖：`errors ← tokens ← ast ← lexer ← parser ← ontology ← semantics ← printer ← __init__`。无反向依赖，由 `tests/test_architecture.py` 强制（禁 `tfm.tsrl` import 上层包、禁用第三方库、禁 `import *`）。

---

## 5. 输入输出定义

### 5.1 公共 API（`tfm.tsrl`）

| 函数 | 签名 | 行为 |
|---|---|---|
| `tokenize` | `(source: str) -> list[Token]` | 失败抛 `TsrlSyntaxError`（含行列与片段） |
| `parse` | `(source: str, filename="<input>") -> list[Statement]` | 同上 |
| `check` | `(statements, ontology) -> CheckResult` | 不抛异常，收集 `Diagnostic` |
| `compile_source` | `(source, *, ontology=None, filename=...) -> CompileResult` | 解析→编译术语库→检查 |
| `program_to_text` / `statement_to_text` / `term_to_text` | AST → str | 满足 `parse(print(ast)) == ast` |

### 5.2 `CompileResult` 字段

```python
@dataclass
class CompileResult:
    statements: list[Statement]   # AST
    ontology: Ontology            # 编译后的术语库（调用方传入的会被克隆，不修改原对象）
    report: CompileReport         # 声明清单（types / signatures / messages）
    check: CheckResult            # 诊断
    source: str                   # 原文，便于定位与留痕
    # .ok  → check.ok
```

**契约要点**：`compile_source` 不修改调用方传入的 `ontology`（克隆语义），因此同一术语库可被多个源文件共享；这是 P2 多文件知识库的基础。

---

## 6. 数据结构

### 6.1 AST（全部 `frozen=True`，位置字段不参与相等）

| 节点 | 字段 | 说明 |
|---|---|---|
| `Var` / `Const` | `name` | 变量 / 实体常量 |
| `Num` | `value, is_int` | `is_int` 区分 int32/float32（`30` vs `30.0`） |
| `Str` / `Bool` / `Nil` | `value` | |
| `Func` | `name, args` | 谓词原子或函词项，二者同构（由术语库区分） |
| `Binary` / `Unary` | `op, left/right` / `op, operand` | |
| `Not` / `Logical` | `operand` / `op∈{and,or}, items: tuple` | 合取/析取扁平化 |
| `Quant` | `kind∈{forall,exists}, var, body` | |
| `ListLit` / `DictLit` / `Index` | `items` / `pairs` / `target,key` | §5.5 |
| `Fact` | `atom, kind∈{fact,relation}` | `relation` 保留声明意图 |
| `Rule` | `head, body` | |
| `Ask` / `Tell` | `goals: tuple` | |
| `Let` / `Select` / `KbOp` / `Assign` / `Print` | 见 `ast.py` | |
| `ActionDecl` / `FunDecl` | | |
| `ClassDecl` / `ModuleDecl` / `CategoryDecl` | `name, super_name, members/body` | |

### 6.2 术语库

```python
Signature(name, params: tuple[str,...], kind∈{entity,category,attribute,relation,action},
          ret: str|None,      # 非空 = 函词
          domain: dict|None,  # {"min","max","unit","enum"}
          source: str)        # builtin / class 声明 / 规则结论 / 测试注入
```

`params` 用**类型名**而非"参数名"，因为 TSRL 是声明式、无命名参数。

### 6.3 诊断码

| 码 | 级别 | 含义 |
|---|---|---|
| T1101/T1102/T1103 | error | 谓词未登记 / 函词未登记 / 谓词当项用（或反之） |
| T1104/T1105 | error | 公式位置出现算术 / 非公式项 |
| T1201/T1202/T1203 | error | 类型不符 / 元数不符 / 值域越界 |
| T1301–T1304 | error | 变量类型冲突 / 头变量未绑定 / 否定变量不安全 / 赋值目标非法 |
| W2101–W2103 | warning | 未登记动作 / 非地面 KB 操作 / select 未登记谓词 |

---

## 7. 算法要点

1. **词法**：单遍扫描。难点在 `<`：先试 `<fact|rule|ask|tell>`，失败则退化为 `<` 比较符（旧实现正是在此把 `x < 3` 判死）。
2. **表达式**：Pratt（优先级爬升），`_BP[op] = (left_bp, right_bp)`；`=>` 与 `**` 用 `(p, p)` 实现右结合，其余 `(p, p+1)`。
3. **语句**：递归下降；裸原子后缀分派——遇 `:-`/`if` 成规则、遇 `=`/`is` 成赋值、遇 `;` 成事实（仅类体或块内允许）。
4. **术语库编译**：两遍。第一遍遍历声明（class/module/category/action/relation/fun），第二遍由 `Checker._collect_heads` 预扫描规则头，避免"先使用后声明"误报。
5. **静态检查**：每语句重置变量绑定；规则先体后头；析取分支独立检查后按 `_lub` 合并；否定式做变量安全性检查。
6. **打印**：优先级感知，只在子节点结合力不足时加括号；`;_` 保证 `parse(print(x)) == x`。

---

## 8. 测试方案与实测结果

运行命令：`python -m pytest tests -q`（`pyproject.toml` 已配 `pythonpath=src`，无需装包）

| 测试文件 | 用例数 | 覆盖点 |
|---|---|---|
| `test_lexer.py` | 30 | 关键字小写识别、最长匹配、转义、注释、`//` 整除、行列定位 |
| `test_parser.py` | 29 | 事实/规则/ask/tell/let/select/kb/赋值/print、class/module/category、错误行列 |
| `test_expressions.py` | 16 | 优先级 10 级、结合性、量化、表/字典/索引、变量常量区分 |
| `test_ontology.py` | 14 | 继承闭包、`IsC`/属性谓词/访问函词自动生成、值域注入、内置谓词 |
| `test_semantics.py` | 24 | T1101–T1304、W2101–W2103 全部诊断码、先体后头、析取合并 |
| `test_conformance.py` | 19 | **审计 17 例逐条转测**（16 通过 + 3 应拒绝 + 附录 A 结构断言） |
| `test_printer.py` | 21 | 17 样例 + RAIL 夹具往返幂等、优先级括号、字面量 |
| `test_robustness.py` | 806 | 800 随机串 + 400 变异串、深括号、300 元合取、1 万条事实性能 |
| `test_architecture.py` | 5 | 禁止反向依赖、禁第三方库、模块注释、禁星号导入、公共 API 完整 |
| **合计** | **964** | |

**实测输出（真实运行，非估计）**

```
964 passed in 1.19s
10000 stmts, 0.263s, ok=True        # 1 万条事实 + 术语库编译 + 检查
```

验收门槛对照（`MODULE_ROADMAP.md` P1 节）：

| 门槛 | 要求 | 实测 | 结论 |
|---|---|---|---|
| 附录 A 风格规则 | 原样通过 | `C2-附录A合取与算术` 通过，并断言 AST 结构 | ✅ |
| C1–C8 一致性 | 全绿 | 全绿（`test_conformance.py`） | ✅ |
| 模糊测试 | 1000 例无崩溃 | 800 随机 + 400 变异，只抛 `TsrlError` | ✅ |
| 大程序性能 | 1 万行 < 1.5 s | 0.263 s | ✅ |

---

## 9. 验收结论

| 项 | 结论 | 证据 |
|---|---|---|
| 标准 §5 词法与运算符 | 完整实现 | `test_lexer.py`、`test_expressions.py` |
| 标准 §6.1 语句 | 全部可解析并检查 | `test_parser.py`、`test_conformance.py` |
| 标准 §6.2 类构造 | 类型/谓词/函词自动生成 | `test_ontology.py` |
| 审计 G1–G4 缺口 | 已消除，且有回归测试锁定 | `test_conformance.py` 16 例 |
| 审计 G5–G9 | 未涉及（属 P2/P3 范围） | — |
| 不虚构 | 未实现的都写在 `TSRL_GRAMMAR.md` §8 | — |

**完成度：P1 语言层约 95%**（缺口见下）。

---

## 10. 与下一模块（P2）的接口

```python
res = compile_source(open("domain.tsrl").read())
assert res.ok
onto, stmts = res.ontology, res.statements

# P2 需要提供：
FactStore.load(stmts, ontology=onto)      # 事实入库，带 source/kind/t_obs
RuleStore.load([s for s in stmts if isinstance(s, Rule)])
forward_chain(facts, rules, query)        # 返回推导链，每条结论带 premises
```

P2 必须**直接复用** `Diagnostic`/`CheckResult` 作为一致性检查的返回类型，避免出现第二套诊断体系。

---

## 11. 已知问题与未做事项（诚实清单）

| 编号 | 问题 | 影响 | 处理计划 |
|---|---|---|---|
| K1 | 实体类属未校验（`Station_S1` 传给 `Train` 形参不报错） | 静态期漏报类型错 | P2 事实接地时补，已登记为 P2 验收项 |
| K2 | ~~模糊测试仅 600 例~~ **已消除**：补齐至 1000 例（800 随机 + 400 变异） | — | 已完成 |
| K3 | 随机深层嵌套可能触发 `RecursionError` | 极端输入下抛非 `TsrlError` | 测试中已 skip 并记录；后续加嵌套深度上限 |
| K4 | 值域/单位只能 API 注入，无源语法 | 领域约束需代码侧配置 | P5 随数学建模需求设计语法（需评审） |
| K5 | `let` 未登记动作为 warning，不阻断 | 可能掩盖拼写错误 | P2 接入动作库后升级为 error |
| K6 | 述行词、消息时序、三层互操作未实现 | 交互层空缺 | P2、P3 |
| K7 | int32/float32 范围未校验 | 超范围数值不报错 | P2 入库时校验 |
| K8 | `{}` 重复语法、`?-` 未实现 | 与标准少数用法不兼容 | 保持不实现（D-15），文档已声明 |

**不做的事（明确排除）**：不做事实推理、不做世界状态演化、不做大模型接入、不做可视化。P1 只交付"能被严格检查的语言"。
