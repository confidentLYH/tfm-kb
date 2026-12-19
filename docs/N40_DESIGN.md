# N40 设计：读法来源标签与反向误读（D-51 / D-52）

> 定位：P3（语义误解型幻觉）的最后一块。N39 解决了「读法不确定时敢不敢停」，
> N40 解决「这个读法是从哪来的」和「窗写反了是数据错还是数据缺」。

## 1 问题：两个探针

### 探针一：同一个 `[10,20)`，来源两种，证据一样

```
check 题面：「T1 占用 [10,20)，T2 占用 [12,16)，容量为 1，是否够用？」
     → proof["bounds"] = {"T1": "[10,20)", "T2": "[12,16)"}

check 库路径：Occupancy(T1, Section_BC, 10, 20) + Occupancy(T2, Section_BC, 12, 16)
     → proof["bounds"] = {"T1": "[10,20)", "T2": "[12,16)"}
```

两条 `bounds` 一字不差，但它们的可信度差一个层级：

- 前者是**题面原文**写的括号，读错了是读错；
- 后者是**库内约定**——`Occupancy/4` 没有开闭字段（N39 已记在限制里），
  半开是我们替数据做的决定。

现在读证据的人分不出这两种。`capacity` 的 note 只说「端点开闭按题面括号计」，
库路径也照说，这句话对库路径是**不成立的**。

### 探针二：窗写反，文本路径说「你没给」

```
「T1 占用 [0,5)，T2 占用 20,10，容量为 1，是否够用？」
     → 「缺占用区间，无法判容量」+ 澄清槽位 occupancy「至少两条占用窗」
```

用户给了两条窗。系统说缺窗。同 N39 的病因：`_intervals` 把 `hi < lo` 的窗当空区间直接丢弃，
丢完只剩一条，于是「数据错」被翻译成「数据缺」。

库路径在 N37 已经分清这件事（`read_windows` 报 `INVERTED`，`abs-08/09` 钉住），
文本路径没跟上。两者补救动作完全不同：

| 情况 | 用户该做什么 | 系统该说什么 |
|---|---|---|
| 信息不足 | 补一条窗 | 缺占用区间 + 问法 |
| 数据错 | 改那条窗的端点 | 端点写反了，先确认 |

把后者说成前者，会让人去补一条已经存在的窗——补完还是错。

## 2 决策 D-51：读法的来源写成字段，不写成 bool

`caliber.SpeedCaliber` 增 `source`，取值四选一：

| 值 | 含义 | 例 |
|---|---|---|
| `text` | 题面原文写了 | `速度记为 30 m/s`、`占用 (10,20]` |
| `kb` | 库内字段声明 | `SpeedUnit(T1, "m/s")` |
| `default` | 都没有，用了默认读法（且两种读法同结论） | `速度记为 20`，限速 120 |
| `convention` | 结构里没有该字段，按约定读 | 库内 `Occupancy/4` 按半开 |

规则：

- `audit_speed(..., declared=..., declared_from=...)`：`declared` 非空时 `source` 取
  `declared_from`（缺省 `kb`，因为调用点多数是库）；`declared=None` 时 `source="default"`。
- 题面调用点（`check/core.py::_check_speed_unit`）显式传 `declared_from="text"`；
  `read_values` 里速度来自库时传 `"kb"`。
- `Interval` 增 `src: str = "text"`；`kb.py` 的两处构造传 `src="convention"`。
- `proof` 新增 `bounds_source`（`{车: 来源}`），**不改** `bounds` 的形状——既有 18 项
  区间测试钉的是 `bounds` 的字符串，动它会逼着改一堆无关断言。
- 结论句按来源换措辞：`text` → 「按题面括号计」；`convention` → 「库内窗无开闭字段，
  按半开约定计」。不再用一句笼统的「按题面括号计」把约定也说成原文。

**为什么不做成 `unit_assumed: bool` 的延伸**：bool 只能区分「假定过 / 没假定过」，
分不出「假定的是 `km/h`」还是「假定的是半开」；也分不出「声明的」与「原文写的」。
而这三者的可复核程度不同：原文可以逐字核对，库声明要查库，约定只能看约定本身。

## 3 决策 D-52：文本路径的窗写反单独报

`_intervals` 保持原样（丢弃空区间），另加 `_inverted(t)`：扫出所有 `hi < lo` 的窗，
返回 `[(车, lo, hi)]`。`_check_capacity` / `_check_gap` 在「少于两条窗」判断**之前**
先看 `_inverted`：

- 有 → `NOT_APPLICABLE`，码 `inverted`，
  note「T2 的占用窗止端 10 早于起端 20：先确认端点，不参与算术」；
  槽位 `occupancy_fix`（`NEEDS_LIBRARY` 里已有这一格，N38 就准备了没接上）。
- 无 → 照旧流程。

**不因为「反正容量够」就放过**：坏窗不进峰值，峰值会偏小，`ENTAILED` 就成了
「用少算的峰值证明够用」。这类结论比拒判危险。

零长度窗（`lo == hi`）**不报 inverted**：它不是写反，是 N37 遗留的未定语义，
本轮不碰，维持既有行为（`Interval.empty` 单点为真时保留、四括号全闭时算一个时刻）。

## 4 实测

### 4.1 探针复测

| 探针 | 之前 | 之后 |
|---|---|---|
| 库路径 capacity 的 `bounds_source` | 无此字段 | `{"T1#1": "convention", "T2#1": "convention"}` |
| 库路径 note | 只说「按段计」 | 同上（来源靠字段，不改句） |
| 题面 `[10,20)` 的 note | 「按题面括号计」（全半开时无尾部） | CONFLICT 不加尾部；非半开时点名 |
| `[20,10)` 容量题 | 「缺占用区间」+ 要求补第二条窗 | `NOT_APPLICABLE` / `inverted` / 「止端 10 早于起端 20：先确认端点」 |
| `[20,10)` 间隔题 | 同上 | 同上 |

### 4.2 全量

| 项 | 结果 |
|---|---|
| 全量测试 | **1656 passed / 0 failed**（1622 + 21 provenance + 13 inverted） |
| `check_all.ps1` | exit 0，示例 **17** 个全过 |
| 题库 | **78 题**（59 可判 / 19 不可判），**七族** |
| 分族 | capacity 21/6、gap 12/4、speed_unit 10/1、boundary 6/1、topology 5/1、caliber 3/3、inverted 2/3 |
| 六指标 | 判定 1.0（59）/ 拒判 1.0（19）/ 幻觉 0.0（19）/ 证据 1.0（59）/ 澄清 1.0（19）/ 收敛 1.0（6） |
| 字面基线 | 0.5593（33/59）/ 0.0 / 1.0 / 0.0 |
| 快照 schema | 3 → **4**（`bounds_source` 进 proof、caliber 加 `source`） |
| G2 / 冻结哈希 / 台账 | 未改动 |

`inverted` 族 2 可判 / 3 不可判：可判的两题钉住「好窗照常判」（`inv-02`）与「零长度闭区间是一个时刻，不算写反」（`inv-05`）；
不可判的三题分别钉住差值 10、只差 1、以及「容量 2 看着够也不许用坏窗算」。

## 5 已知限制

1. `bounds_source` 只标来源，不标「库内若改成全闭会怎样」——那需要库层先有开闭字段。
2. 库内 `Occupancy/4` 仍然没有开闭字段，`convention` 是**记账**，不是读出来的。
3. `inverted` 只在文本路径新报；库路径仍由 `knowledge.windows.read_windows` 报，
   两条路径的码名相同但实现分离（将来应合并，本轮不动）。
4. 单位只审速度；容量、间隔、长度都没有单位口径。
5. 零长度窗、跨日窗仍未定。
6. `source` 记的是「谁提供了读法」，不校验该读法本身是否正确——库声明错了照样按错的算。

## 6 不能说的话

- 不能说「读法来源已可追溯」——只有速度单位和区间开闭两处有来源字段；
- 不能说「库内窗现在能读开闭了」——仍然约定半开；
- 不能说「窗写反已被全面拦住」——只拦文本路径，且只拦 `hi < lo`；
- 不能说「数据错和缺数据已经完全分清」——零长度、跨日两类仍在灰区；
- 不能说「来源标签让结论更准」——它只让证据更可复核，结论数字一个没变；
- 不能说「`convention` 是标准规定」——它是本项目对无字段结构的读法约定。

## 7 文件

| 文件 | 改动 |
|---|---|
| `src/tfm/semantics/caliber.py` | `SpeedCaliber.source`；`audit_speed(declared_from=...)`；四个来源常量 |
| `src/tfm/check/core.py` | `Interval.src`；`_inverted`；容量/间隔先报 `inverted`；`bounds_source`；按来源换 note 措辞 |
| `src/tfm/check/kb.py` | 两处 `Interval(..., src="convention")` |
| `src/tfm/check/speed.py` | 库/题面两条来源分别传 `declared_from` |
| `src/tfm/explain/policy.py` | 登记 `inverted` |
| `src/tfm/bench/verifiable.py` | 新增 `inverted` 族 5 题；`REQUIRED_PROOF_KEYS` 加该族；`SNAPSHOT_SCHEMA=4` |
| `tests/test_provenance.py` | 新增：来源四态、bounds_source、note 措辞 |
| `tests/test_inverted_text.py` | 新增：文本窗写反、混合好窗坏窗、零长度不报 |
| `examples/17_provenance.py` | 新增：两种来源并排 + 窗写反 |
| 文档 | HANDOFF / DEVELOPMENT_LOG / MODULE_ROADMAP / README / check_all.ps1 |

## 8 下一步

- P3 收尾：零长度窗与跨日窗只在读取层单列 `ZERO` / `WRAP` 状态（只报不改），
  改判定要另开决策。
- P4：与 TransGPT 类模型对接——先把 `tfm_check` 契约（1.1）做成可被外部模型调用的
  JSON 接口样例，再做最小对照实验。**不先承诺效果**。
