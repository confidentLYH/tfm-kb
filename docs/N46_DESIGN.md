# N46 设计：一条窗的容量题，问得出、答得上（D-59）

> 依据：《基于 TSRL 的交通领域基础大模型设计指导手册 V2.0》§20.4（知识视图）、
> §20.6（可验证性）、K6 解释/澄清线。
> 本单元的题目不是"再加一个检查"，而是**检查器拒判时说的话，用户能不能照着答**。

---

## 1 问题：三个探针（均已实测，E2）

### 1.1 探针 A：区段名被截成一个字

```
Q: B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？
→ action=clarify  codes=['unbound']
  clarify=[{"slot": "occupancy", "target": "C",
            "ask": "C 至少两条占用窗（各自的起止时刻）"}]
```

`B—C` 在系统里被解析成区段短名 `C`，然后这个短名直接进了问句。
用户看到的是一次"要求补数据的通知"，可这句话既没指明是哪个区段，也没说清"两条"从哪来。

### 1.2 探针 B：内部标识直接泄露给用户

题库里的同类题（`cap-22`、`gap-13`）更糟：

```
Q: BC 区段容量为 1，是否超容量？
→ clarify=[{"slot": "occupancy", "target": "Section_BC",
            "ask": "Section_BC 至少两条占用窗（各自的起止时刻）"}]
```

`Section_BC` 是本系统的内部事实名，不是用户说的词。用户嘴里是「BC 区段」。

### 1.3 探针 C：用户已经把答案说了，系统听不见

```
Q: B—C 区段容量为 1，T1 占用 [0,5)，本区段只有这一列车，是否超容量？
→ 与探针 A 逐字相同：clarify，要求"至少两条占用窗"
```

用户明说「只有这一列车」——这恰恰是判容量所需要的信息，因为一列车占一个区段，
容量 ≥ 1 就必然不超。系统照旧要"两条"。

**这不是措辞问题，是把一个可答的问题变成了不可答的问题。**

### 1.4 探针 D：说「要澄清」，列不出要澄清什么

```
Q: T1 在 B—C 区段占用多少？
→ action=clarify  codes=['unbound']
  clarify=[]                      ← 空列表
  answer=「缺占用起始时刻，不能默认填 0 / …还需要：占用起始时刻。」
```

正文说得出缺什么（起始时刻），结构化字段却是空的。
`contract.clarify_of` 的 docstring 早就写明「要问但列不出来」和「没有要问的」必须分开，
这次是前者被当成了后者。上游拿到 `clarify=[]` 只能当"没得问"处理。

---

## 2 现状机制：为什么会这样（E3 代码阅读）

| 现象 | 代码位置 | 原因 |
|---|---|---|
| 区段名只剩一个字 | `check/core.py::_check_capacity` → `_section_of(t)` | 返回的是**短名**（`B—C` → `C`），这个短名一路被当作 `target` 用 |
| 泄露 `Section_BC` | 库路径 `check/kb.py` 的槽位构造 | 那里用的是事实里的区段常量名 |
| 「只有这一列车」听不见 | `_check_capacity` 的 `if len(iv) < 2:` | 硬编码"少于两条就拒判"，没有"只有一列车"这个状态 |
| `clarify=[]` | `compile/compiler.py::_p_occupy` 返回 `Compiled(NOT_APPLICABLE, …, "缺占用起始时刻")`，`missing` 为空 | 编译器只管说"缺什么"，没有槽位概念；上层也没兜底 |

一句话概括：**拒判的理由写得很清楚，拒判之后要用户补什么，写得既不完整也不像人话。**

---

## 3 决策 D-59：拒判可以，但问句必须答得出

六条规则，逐条可测。

### R1 问句里的人名、地物名必须是用户说的那个词

- `target` 保留内部 id（程序用），新增 `label` 存**人话名**（`B—C 区段`、`BC 区段`）。
- `ask` 里**不得出现**下划线标识（`Section_BC`）、也不得只出现单个字母（`C`）。
- 判定标准可机检：`ask` 里出现 `_` 且形如 `Section_`/`Has` 前缀 → 不合格。

### R2 只有一条占用窗时，先问"还有没有别的车"

- `len(iv) == 1` 且是容量/间隔题 → 槽位 `other_trains`：
  「除 T1 之外，B—C 区段上还有别的列车占用吗？」
- 不再说「至少两条占用窗」——这句话把"造数据"的责任推给了用户。

### R3 「没有」是一个合法答案，答了就能判

- 答否 → 注入一句「本区段只有 T1 一列车占用」→ 检查器识别该声明：
  - 容量题：峰值 1 ≤ 容量 → `ENTAILED`，附码 `partial_occupancy`；
  - 间隔题：只有一列车，两车之间的间隔约束无从违反 → `ENTAILED`，附码 `partial_occupancy`；
  - `proof` 记 `occupancy_count: 1`、`sole_train: true`；
  - `caveats` 派生一条：「只按 1 条占用窗判定；未登记的列车不会被发现」。

### R4 答「有」就接着问那条窗

- 答是 → 返回 `window_fix` 槽位：「另一列车的占用起止时刻（写成 `T2 占用 [起,止)`）」。
- 不再要求"至少两条"——一次问一条。

### R5 一条窗都没有时，要一条，不要两条

- `len(iv) == 0` → 槽位 `window_fix`：「T1 在 B—C 区段的占用起止时刻」。
- 措辞里不出现"至少两条"。

### R6 说「要澄清」就不许给空列表

- `action == "clarify"` 且 `clarify == []` → 从题面抽车名、区段名，补一个 `window_fix` 槽位。
- 兜底位置放在 `explain/answer.py`（一处），不顺带改编译器：编译器说不清槽位是它的职责边界，
  上层补齐是上层的职责。

---

## 4 为什么不自动判「够用」

单窗 + 容量 1，数学上峰值 ≤ 1，看起来可以直接答 `ENTAILED`。**不做。**

理由：系统手上只有一条窗，它**不知道**这一段还有没有别的车。
- 若有别的车而没登记，直接答"够用"就是拿一条数据去担保全体——这正是 N36 定的幻觉率指标要抓的东西。
- 手册 §20.4 的立场是：结论必须可归因到可见事实。一条窗不构成"全体"。

所以这条路上只有两种诚实做法：**要么问一句，要么拒判**。D-59 选"问一句"，
因为用户一句话就能答，而拒判要用户自己猜系统缺什么。

**这条边界必须写清楚**：「没有别的车」是**用户的声明**，不是系统核实过的事实。
系统把它记进 `proof.sole_train_source = "user"`，不写成 `"kb"`。

---

## 5 影响面（实测）

| 项 | 改动前 | 改动后（预期） |
|---|---|---|
| 题库 19 道不可判题 | `capacity` 2 / `occupancy` 4 / `occupancy_end` 1 / `min_gap` 2 / `topology` 1 / `speed_limit` 1 / `occupancy_fix` 2 / `speed_unit` 3 / `window_fix` 3 | `occupancy` 4 → `other_trains` 4；其余不变 |
| 这些题的 action | 全部 `clarify` | 仍全部 `clarify`（只改问法） |
| 六指标 | 判定 1.0 / 拒判 1.0 / 幻觉 0.0 / 证据 1.0 / 澄清 1.0 / 收敛 1.0 | 应全不变；若变，说明改坏了，必须查 |
| 快照 | 78 行 | 预计 `slots` 字段变化，verdict/action 不变 |

`bnd-07` 的 `target` 目前是 `None`（问句写成「该区段 至少两条…」），本单元一并修成人话名。

---

## 6 实现要点

| 文件 | 改动 |
|---|---|
| `check/core.py` | `_slot(name, target, ask, label=None)`；新增 `_sec_label(t)` 取题面原写法；`_check_capacity` / `_check_gap` 的 `len(iv)` 分支拆成 0 / 1 / 坏窗三路；新增 `_sole_train(t)` 识别「只有这一列车」声明；单窗 + 声明 → `ENTAILED` + `partial_occupancy` |
| `explain/answer.py` | `clarify` 为空时的兜底槽位 |
| `llm/dialog.py` | `SUPPLIABLE` 加 `other_trains`；`_sentence` 处理是否答案（注入固定句子）；`_check_domain` 校验是否词；答「有」→ 引导到 `window_fix` |
| `explain/policy.py` | `partial_occupancy → explain` |
| `llm/contract.py` | `caveats_of` 派生一条（`sole_train` 存在时） |

---

## 7 已知限制

1. **「没有别的车」是用户声明，不是核实过的事实**。系统无法发现未登记的列车。
2. 只覆盖容量与间隔两条路径；拓扑、超速、单位口径不管。
3. `other_trains` 只认"有/没有"两类回答；「可能有」「不确定」按拒收处理，不猜。
4. 单窗判定给了 `ENTAILED`，但它证明的是"按这 1 条窗不超"，不是"这条线不超"。
5. 区段人话名靠题面正则取，题面写法古怪时（如 `B-C`、`BC`）给出的是原样字符串，
   不做归一化——归一化会引入新的"系统替你改写"风险。

---

## 8 不能说的话

- 不能说「单窗问题解决了」——靠用户确认，系统自己判不了。
- 不能说「只有一列车时结论可靠」——只对已登记的这 1 条窗可靠。
- 不能说「问句质量有客观标准」——R1 的机检只查"有没有泄露标识符"，查不出"人读不读得懂"。
- 不能说「系统能自动补全占用信息」——它只会问，不会补。
- 不能说「`clarify=[]` 已全面消除」——只在 `route=check` 且兜底能抽到车/区段时生效。

---

## 9 下一步

- 非 yes/no 的模糊回答（「大概吧」「有吧」）当前按拒收，是否要追问一轮，等真实对话样本再定。
- `other_trains` 若长期存在，应升级成 `occupancy_count` 的一等字段（用户报"共 3 列车"），
  而不是一问一条窗。

---

## 10 实现后的实测验收（E2）

### 10.1 四个探针的改后行为

| # | 题面 | 改前（实测） | 改后（实测） |
|---|---|---|---|
| A | `B—C 区段容量为 1，T1 占用 [0,5)，是否超容量？` | ask = 「C 至少两条占用窗（各自的起止时刻）」，槽位 `occupancy`（NEEDS_LIBRARY，补不了） | ask = 「除 T1 之外，B—C 区段上还有别的列车占用吗？有就说车次，没有就说「没有」」，槽位 `other_trains`（可补） |
| B | 题库 `cap-22`（库路径） | ask = 「Section_BC 至少两条占用窗（各自的起止时刻）」 | ask = 「除 T1 之外，BC 区段上还有别的列车占用吗？」 |
| C | `…，本区段只有这一列车，是否超容量？` | 与 A 逐字相同（信息丢失） | `explain` / `ENTAILED` / `partial_occupancy`；peak 1、capacity 1、`occupancy_count=1`、`sole_train_source=user`；caveat：「只按 1 条占用窗判定（「只有这一列车」是你说的，系统无法核实未登记的列车）」 |
| D | `T1 在 B—C 区段占用多少？` | `clarify` 且 `clarify=[]` | `clarify` + 槽位 `window_fix`（target `T1`，label `B—C 区段`） |

间隔题的对照：`B—C 区段最小间隔 3，T1 占用 [0,5)，只有这一列车，是否满足？`
→ `ENTAILED` / `partial_occupancy` / `compared=0`——一列车没有「两车之间」，
这条必须说出来，否则 `compared=0` 会被读成「比过了都没问题」。

### 10.2 多轮与拒收

| 输入 | 结果 |
|---|---|
| 答「没有」 | 按单窗判定（`ENTAILED` + `partial_occupancy`） |
| 答「有」 | 拒收 `need_window`，提示直接给那条窗（`T2 占用 [5,10)`） |
| 答「大概吧」 | 拒收 `no_yes_no`——这一格只收「有 / 没有」 |
| 零窗时 | 只要一条：`window_fix`「B—C 区段上一列车的占用起止时刻」，不说「至少两条」 |

### 10.3 回归与不变量

| 项 | 结果 |
|---|---|
| `python -m pytest tests -q` | **1863 passed / 0 failed**（N45 的 1825 + N46 的 38） |
| `pwsh -File ./check_all.ps1` | exit 0，`TOTAL=1863 FAIL=0 ERR=0 TIME=13.15s`，**24 个示例全 `[OK]`** |
| 题库 78 题 verdict / action | **0 变化**（六指标维持 1.0 / 1.0 / 0.0 / 1.0 / 1.0 / 1.0） |
| 快照 | `SNAPSHOT_SCHEMA` 4 → 5，rows 增 `slots`，78 行重生成 |
| 冻结哈希 | `gold_sha256` / `input_sha256` 未变 |

### 10.4 改动文件

`src/tfm/check/core.py`、`src/tfm/check/kb.py`、`src/tfm/explain/answer.py`、
`src/tfm/explain/policy.py`、`src/tfm/llm/dialog.py`、`src/tfm/llm/contract.py`、
`src/tfm/bench/verifiable.py`；新增 `tests/test_n46_single_window.py`（37 项）、
`examples/24_single_window.py`（八块）；改写 `tests/test_dialog.py` 两条、`tests/test_explain.py` 一条。

