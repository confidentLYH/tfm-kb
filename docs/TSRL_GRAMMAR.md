# TSRL 语言规范（P1 实现口径）

> 状态：**P1 已实现并测试**（564 项测试通过，见 `docs/DEVELOPMENT_LOG.md`）
> 基准：T/ITS 0293.1~0293.5-2025《交通语义表示语言》系列标准
> 本文只描述**代码真实支持**的语法。凡是标准有而代码未实现的，明确列在 §8；
> 凡是项目补充的（标准未规定的空白），一律标注 `[扩展]` 并在 §7 给出依据。

---

## 1. 语言分层

| 层 | 内容 | 对应标准 | 实现文件 |
|---|---|---|---|
| L0 字符与记号 | 字符集、标识符、关键字、字面量、注释 | 0293.2 §5.1–§5.5、§5.7 | `lexer.py` |
| L1 运算符 | 6 比较 + 7 算术 + 4 量词 + 5 逻辑 + 分隔符 | 0293.2 §5.6 表2–表6 | `lexer.py`、`parser.py` |
| L2 语句 | 事实、规则、询问、告知、操作、类构造 | 0293.2 §6.1、§6.2 | `parser.py`、`ast.py` |
| L3 术语库 | 类型体系、谓词签名、类继承 | 0293.1 §4.2/§4.3、0293.2 §6.2 | `ontology.py` |
| L4 静态语义 | 类型、元数、值域、变量安全 | 0293.4 §8.3 | `semantics.py` |
| L5 输出 | AST → 文本（可回读） | — | `printer.py` |

---

## 2. 词法

### 2.1 字符集与注释
- 允许 ASCII 可打印字符与 UTF-8 中文（字符串与注释内）。标识符限 ASCII 字母、数字、下划线。
- 注释：`#` 至行尾（0293.2 §5.7）。**`//` 不是注释**，它是整除运算符（见 §4）。

### 2.2 标识符与大小写约定
```
ident      ::= (letter | "_") { letter | digit | "_" }
```
约定（**P1 新增的关键语义区分**，标准只规定字符集，未规定大小写语义）：

| 形式 | 含义 | 例 |
|---|---|---|
| 首字母小写 或 `_` | 变量 | `v`、`s`、`_`（匿名变量） |
| 首字母大写 | 实体/类常量 | `Train_T001`、`Vehicle` |
| `Name(...)` | 谓词或函词调用 | `HasTrainSpeed(Train_T001, 90)` |

### 2.3 关键字（24 个，标准 §5.3 表 1）
```
module  category  class  fact  relation  action  rule  fun
let  select  asserta  assertz  retract  ask  tell  print
false  true  nil  and  or  not  forall  exists
```
`[扩展]` 另加 2 个：`if`（`:-` 的同义词）、`is`（同址赋值）。

**只在小写时识别为关键字**：`Class`、`Rule_A` 仍是普通标识符，避免实体名被误判。

### 2.4 字面量
| 类型 | 写法 | 说明 |
|---|---|---|
| int32 | `42`、`-7` | 负号在字面量紧邻数字时并入常量（`-12` 是常量，不是 `0-12`） |
| float32 | `3.14`、`-0.5` | 必须含小数点 |
| bool | `true` / `false` | |
| nil | `nil` | |
| string | `"abc"` | 支持 `\n`、`\t`、`\"`、`\\`；未定义转义报错 |
| 表 | `[1, 2, 3]`、`[]` | 0293.2 §5.5.1 |
| 字典 | `{1: "green", 2: "red"}` | 0293.2 §5.5.2 |
| 索引 | `queue[0]`、`dict[k]` | 0293.2 §5.5 |

---

## 3. 语法（EBNF）

```ebnf
program        ::= { statement } EOF

statement      ::= block | simple_stmt
block          ::= "<" ("fact"|"rule"|"ask"|"tell") ">" { item } "</" ... ">"

item           ::= fact_stmt | rule_stmt | ask_stmt | tell_stmt | call_stmt

fact_stmt      ::= [ "fact" ] atom ";"
relation_stmt  ::= "relation" atom ";"                 (* 关系声明 *)
action_stmt    ::= "action" atom ";"                   (* 动作声明 *)
rule_stmt      ::= "rule" [ rule_id [ rule_name ] ] atom (":-" | "if") body [ rule_meta ] ";"
rule_id        ::= ident                                  (* RuleID，规则库内唯一 *)
rule_name      ::= "<" 任意非'>'文本 ">" | ident          (* RuleName，支持中文 *)
rule_meta      ::= "priority" [ "-" ] integer             (* §7.1 表1 优先级 *)
                 | "category" ( ident | 中文类别名 )      (* §7.4 表2 八类规则 *)
ask_stmt       ::= "ask" atom { "," atom } ";"
tell_stmt      ::= "tell" atom { "," atom } ";"
call_stmt      ::= atom ";"                            (* 仅类体/块内 *)

body           ::= disj { ("," | "&" | "and") disj }    (* 逗号 = and，可混用 *)
disj           ::= conj { ("|" | "or") conj }
conj           ::= unary_formula { ("&" | "and") unary_formula }

unary_formula  ::= "not" unary_formula | "!" unary_formula | quantified | comparison | atom | "(" body ")"
quantified     ::= ("forall" | "exists") ident unary_formula
comparison     ::= expr ("=="|"!="|">"|"<"|">="|"<=") expr

let_stmt       ::= "let" atom { "," atom } ";"
select_stmt    ::= "select" "(" ident ")" ";"
kb_stmt        ::= ("asserta"|"assertz"|"retract") ( atom | "(" atom ")" ) ";"
assign_stmt    ::= term ("=" | "is") expr ";"
print_stmt     ::= "print" (expr | "(" expr ")") ";"

class_decl     ::= "class" ident [ "(" ident ")" ] "{" { class_member } "}" [ ";" ]
class_member   ::= atom ";" | rule_stmt | fun_decl | class_decl | functional_decl
functional_decl ::= "functional" atom ";"              (* 函数性属性标记 *)
module_decl    ::= "module" ident "{" { decl } "}"
category_decl  ::= "category" ident "{" { decl } "}"
fun_decl       ::= "fun" ident "(" ident { "," ident } ")" "=" expr ";"

expr           ::= 见 §4 优先级表
atom           ::= ident [ "(" [ term { "," term } ] ")" ]
term           ::= expr
```

`decl ::= class_decl | module_decl | category_decl | action_stmt | relation_stmt | fun_decl | let_stmt`

---

## 4. 运算符优先级与结合性

数值越大结合越紧；与 `parser._BP` 一一对应，并由 `printer._PREC` 反向复现括号。

| 优先级 | 运算符 | 结合性 | 标准依据 |
|---|---|---|---|
| 1 | `<=>` | 左 | 0293.2 §5.6 表5 |
| 2 | `=>` | **右** | §5.6 表5（`P => Q => R` ≡ `P => (Q => R)`） |
| 3 | `or`、`\|` | 左 | §5.6 表5 |
| 4 | `and`、`&`、`,` | 左 | §5.6 表5、§6.1.2 |
| 5 | `not`、`!` | 前缀 | §5.6 表5 |
| 6 | `==` `!=` `>` `<` `>=` `<=` | 左 | §5.6 表2 |
| 7 | `+` `-` | 左 | §5.6 表3 |
| 8 | `*` `/` `//` `%` | 左 | §5.6 表3 |
| 9 | 一元 `-` `+` | 前缀 | — |
| 10 | `**` | **右** | §5.6 表3 |
| 99 | 原子：字面量、标识符、`f(...)`、`[...]`、`{...}`、`a[i]`、`(expr)` | — | §5.5 |

`forall` / `exists` 的体按优先级 5 解析（比 `and` 松、比比较紧），`forall x P(x) and Q(x)` 解析为 `forall x (P(x)) and Q(x)`；需要覆盖合取时加括号。

---

## 5. 语句与语义分组

| 语句 | 标准条款 | P1 处理 |
|---|---|---|
| `fact P(...)` | §6.1.1 | 解析 + 签名检查；写入知识库在 P2 |
| `relation P(...)` | §4.2（关系）、§6.1.1 | 登记关系签名 `[扩展]`（标准列了关键字但未给句法） |
| `action A(...)` | §4.2（动作）、§6.1.5 a) | 登记动作签名 |
| `rule H :- B` / `H if B` | §6.1.2 | 解析 + 头变量安全检查；求值在 P2 |
| `rule R1 <名称> H :- B priority N category X` | 0293.4 §7.1 表1（五要素） | 解析 RuleID/RuleName/Priority/Category，入库校验见 P2 `RuleStore` |
| `ask` / `tell` | §6.1.3、§6.1.4 | 解析 + 签名检查；交互引擎在 P2 |
| `let A(...)` | §6.1.5 a) | 解析；未登记动作仅告警（领域动作库在 P2 接入） |
| `select` / `asserta` / `assertz` / `retract` | §6.1.5 b) | 解析 + 地面项检查；执行在 P2 |
| `=` / `is` | §6.1.5 c) | 解析 + 目标合法性检查；求值在 P2 |
| `print` | §6.1.5 d) | 解析（支持完整表达式） |
| `class C(S) { … }` | §6.2 | 编译为类型 + `IsC/1` + 属性谓词 + 访问函词 |

### 5.1 类构造自动生成物（§6.2 d)）
`class Train(Vehicle) { HasTrainSpeed(Train, Float); }` 生成：

| 生成物 | 形式 | 说明 |
|---|---|---|
| 类型 | `Train <: Vehicle <: Entity` | 继承链 |
| 类别谓词 | `IsTrain(Train)` | 自动 |
| 属性谓词 | `HasTrainSpeed(Train, Float)` | 类体声明 |
| 属性访问函词 | `HasTrainSpeed(Train) → Float` | 仅当首参显式声明为本类 |
| 内置 | `Member/2`、`PropertyOf/1`、`PropertyOf/2`、`Subset/2`、`TypeOf/1→Class` | 全局 |

规则头首次出现即登记为派生谓词（`source="规则结论"`），保证"先声明后使用"与"同文件任意顺序"都成立。

---

## 6. 标准条款 → 实现位置

| 标准条款 | 内容 | 实现 | 测试 |
|---|---|---|---|
| 0293.1 §4.2 | 五类语义单位 | `ontology.KINDS` | `test_ontology.py` |
| 0293.1 §4.3 | 术语库三段式 | `module/category/class` 编译 | `test_conformance.py::C8` |
| 0293.2 §5.1–5.3 | 字符集/标识符/24 关键字 | `tokens.py`、`lexer.py` | `test_lexer.py` |
| 0293.2 §5.4 | 基本类型 | `Num/Str/Bool/Nil` | `test_expressions.py` |
| 0293.2 §5.5 | 表/字典/索引 | `ListLit/DictLit/Index` | `test_expressions.py` |
| 0293.2 §5.6 表2–表5 | 运算符与优先级 | `parser._BP`、`printer._PREC` | `test_expressions.py` |
| 0293.2 §5.6 表6 | 分隔符 | `K.COMMA/SEMI/COLON` | `test_lexer.py` |
| 0293.2 §6.1.1 | 事实与单句 | `Fact` | `test_parser.py` |
| 0293.2 §6.1.2 | 规则（`:-`/`if`、`{}`） | `Rule` | `test_parser.py`、`C2` |
| 0293.2 §6.1.3/4 | ask/tell | `Ask`/`Tell` | `test_parser.py` |
| 0293.2 §6.1.5 | 操作 | `Let/Select/KbOp/Assign/Print` | `test_parser.py` |
| 0293.2 §6.2 | 类构造 | `ontology._compile_class` | `test_ontology.py` |
| 附录 A | 合取 + 算术规则 | `C2-附录A合取与算术` | `test_conformance.py` |

---

## 7. 项目补充项（`[扩展]`）及其依据

标准对下列位置"有名字、无句法"，P1 按最小必要原则补齐，均**不改变已有语法**（兼容超集）：

| 编号 | 扩展 | 原因 | 兼容性 |
|---|---|---|---|
| E1 | `relation P(T1, T2);` 关系声明 | §5.3 表1 有 `relation` 关键字，§6 未给句法 | 纯新增语句，不影响旧程序 |
| E2 | `action A(T1);` 动作声明 | 同上（`action`） | 同上 |
| E3 | `fun f(x, y) = expr;` 函词声明 | 同上（`fun`），且 §6.2 只允许类体内使用函词 | 同上 |
| E4 | `is` 同址赋值 | §6.1.5 c) 描述"同址"但未给符号 | 同上 |
| E5 | `if` 作 `:-` 同义词 | §6.1.2 提到 "if" 写法 | 同上 |
| E6 | 规则头自动登记派生谓词 | 标准未规定"使用前必须先声明"，为保证可用性 | 仅放宽，不收紧 |
| E7 | `rule R1 <中文名称> … priority N category X` 规则元数据 | 0293.4 §7.1 表1 要求规则含 RuleID/RuleName/Condition/Conclusion/Priority，§7.4 表2 要求归入八类，但 0293.2 语法未给写法 | 纯新增可选段；无元数据的旧规则仍按原样解析 |
| E8 | 类体内 `functional Name(T, V);` | §8.4 冲突检测需要"函数性属性"概念，规范未给表达手段 | 纯新增语句，与 `functional` 关键字无关的旧程序不受影响 |
| E9 | `<中文规则名>` 作为 `ANGLE_TEXT` 记号 | 标准附录 A 的规则名本身是中文（`Rule1 <状态识别规则>`），原词法器会把它判成块标签 | 仅当 `<` 后紧跟非 ASCII 且无空白时取原始文本；`x < 3` 等比较语义不变 |

详细决策记录见 `docs/P1_GRAMMAR_DECISIONS.md`。

---

## 8. 尚未实现（诚实清单）

| 项 | 标准位置 | 现状 | 计划 |
|---|---|---|---|
| `?-` 交互查询符 | 旧实现私加，非标准 | 词法可识别，语法未接入 | 不实现（非标准），见 I5 |
| `{}` 零次或多次重复 | §6.1.2 | 语法记号未支持 | P2 规则引擎已落地，仍不改动该记号（有测试固化"拒绝"行为） |
| 值域/单位声明语法 | §4.3 提及 | 仅 API `with_domain()` 注入，无源语法 | P5（数学建模需要时） |
| 数值精度到 int32/float32 | §5.4 | Python 原生精度，未做范围检查 | P2 事实入库校验范围，精度截断仍未做 |
| 述行词（8 种）语义执行 | 0293.3 | 仅解析，未执行 | P3（消息层随世界模型一起做） |
| 三层互操作 | 0293.5 | 未涉及 | P3 |
