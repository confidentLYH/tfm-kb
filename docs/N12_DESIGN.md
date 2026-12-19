# N12 设计：占用签名的修复（D-21）与「编译→规则」链路闸门

> 一句话：把 D-20 的静默失效修掉，并加一道**静态对账**测试，让同类缺陷在提交前就红。

## 1 被修的是什么

N11 审计发现 D-20：夹具本体里 `Occupies` 是**二元** `Occupies(Train, Track)`，
而 N4 编译器把「T1 自 10:00 起占用区段 B—C」编成**三元** `Occupies(T1, Section_BC, 10)`。

后果不是报错，而是**静默失效**：

```
编译产物  Occupies(T1, Section_BC, 10)      ← 3 元事实
规则头    SpeedWarning(t) :- Speed(t,s), Occupies(t,tr), ...   ← 只要 2 元
```

二元规则头的 `Occupies(t,tr)` 永远匹配不到三元事实，规则一条也不触发；
而 B1 家族的评测只比对 `claims` 文本，从不跑推理，于是 90 条样本全绿、
B1 15/15，缺陷却一直在。**这是本轮最值得记的教训：单点测试全绿 ≠ 链路通。**

## 2 两个候选方案

| 方案 | 做法 | 问题 |
|---|---|---|
| A：把占用统一成四元 | `Occupies(Train, Section, Start, End)`，规则改为区间包含判断 | 规则体内没有"当前时刻"变量可用；要么注入 `Now/1` 事实（引擎不支持时刻常量绑定），要么每条规则硬编码时间字面量；且 `Occupancy` 无法表达"止未知" |
| B：按职责拆两个谓词 | `Occupies/2` 时点态（规则层用）；`Occupancy/4` 占用窗（约束层用，止未知记 `"open"`） | 需要在夹具里多声明一个关系；两个谓词之间的一致性要靠测试保证 |

选 **B**。理由是它对应手册 §20.5 示例 B 的语义要求："按半开区间定义…对未知起止时间不得猜值"：

- 规则层要回答的是"这条列车**此刻**是否在该区段上"，这正是二元、时点态的问题；
- 容量/间隔要回答的是"两个**区间**是否交叠"，需要起止两端，且止未知时必须显式留空，
  不能填 0，也不能填一个"看起来合理"的数（那正是 N4 里"缺起始时刻不默认填 0"的同一条原则）。

## 3 决策 D-21（取代 D-20）

```
Occupies(Train, Track)                        # 时点态：此刻在区段上。规则头互操作的就是它
Occupancy(Train, Track, Float, String)        # 占用窗：[起, 止)，半开；止未知 = "open"
```

- `Occupancy` 的第 4 个参数用 **String** 而非 Float：因为要能装下 `"open"`。
  这是刻意的类型妥协，代价是"止时刻"不能直接参与算术，必须在检查器里先解析。
- `"open"` 与 `SectionState(Section, "occupied")` 的字符串风格一致，不用新造关键字。
- 编译器对同一句「T1 自 10:00 起占用区段 B—C」产出**三条**事实：
  `Occupies(T1, Section_BC)`、`Occupancy(T1, Section_BC, 10, "open")`、
  `SectionState(Section_BC, "occupied")`，两条 claims。

## 4 改动清单

| 文件 | 改动 |
|---|---|
| `src/tfm/compile/compiler.py` | `_p_occupy` 改产两谓词；claims 由 1 条变 2 条；注释写明 D-21 理由 |
| `bench/seeds.py` | S-B1-02 的 `pred/arity` 改 `Occupies/2`，claims 两条，fixture 两条事实 |
| `bench/reference.py` | `SIGNATURES`：`Occupies: 3 → 2`，新增 `Occupancy: 4` |
| `bench/gate_runner.py` | `SRC_SPEED`/`SRC_COMPLIANT` 补 `relation Occupancy(Train, Track, Float, String);` |
| `bench/n6_scenarios.py` | `KB_OCCUPY` 的 `Occupies(Train, String, Float)` → 二元 + `Occupancy/4`（第三处签名分裂，一并消掉） |
| `bench/heldout_compile.py` | 留出句期望 claims 同步 |
| `tests/test_compile.py` | 占用断言改两条 claims；`to_tsrl` 解析数 2 → 3 |
| `tests/test_bench_contract.py` | 夹具回环允许一条样本多条事实 |
| `tests/test_ingest.py` | 「钉住缺陷」测试改为「元数已统一」回归闸 |
| `tests/test_chain.py` | **新增**，见 §5 |

## 5 新增的链路闸门（`tests/test_chain.py`，7 项）

| 测试 | 钉住什么 |
|---|---|
| `test_compiled_facts_are_accepted_by_ontology` | 编译产物三谓词都能过本体签名检查 |
| `test_rule_fires_from_compiled_facts` | **D-20 回归**：132 > 120 且在区段上 → `SpeedWarning(T1)` 必须被推出 |
| `test_gate_confirms_the_derived_claim` | 守门器对该结论给 `ENTAILED` 且带证明步 |
| `test_without_occupancy_rule_does_not_fire` | 去掉 `Occupies/2`（只留 `Occupancy/4`）→ 规则不触发，守门器答 `UNKNOWN` 而非 `REFUTED` |
| `test_slow_train_makes_rule_silent_but_refuted` | 80 < 120 → 不是"未知"而是可反证 |
| `test_compiler_arity_matches_fixture_ontology` | **静态对账**：扫描 `bench/*.py` 的 `relation`/`functional` 声明，编译器产出的谓词元数必须落在声明集合内 |
| `test_open_end_is_never_guessed_as_number` | 占用窗止未知必须是 `"open"`，不得是任何数字 |

静态对账那条是这轮真正的防线：它不跑推理，只做"编译层 ↔ 夹具本体"的签名对账，
因此能在**任何**样本被评测之前就把 D-20 这类漂移抓出来。

## 6 真实结果（2026-12-18 实跑）

| 指标 | 改前 | 改后 |
|---|---|---|
| 全量测试 | 1288 passed | **1295 passed / 0 failed / 6.95 s** |
| B1（bench 内 15 条） | 15/15 | **15/15**（样本重建后一致） |
| 留出集 10 条 | 9/10 | **9/10**（H8 仍为已知限制） |
| N6 场景 | 8/8 | **8/8** |
| G2：A5 / A4 / A3′ 覆盖率 | 56.67 / 50.00 / 36.67 % | **不变** |
| G2：选择性风险 | 0.00 / 33.33 / 45.45 % | **不变** |
| 本体漂移率 | 81.25%（13/16） | **82.35%（14/17）** |
| `gold_sha256` | `459a3ebb…` | `d2f69f07…`（样本因签名变化重建） |

G2 三配置数字完全不动，说明这次是**纯签名修复**，没有偷偷改动实验结论；
漂移率从 81.25% 升到 82.35%，是新增 `Occupancy` 这个本地自造谓词带来的——
这正是"漂移率是诚实度量"的表现，不掩盖。

## 7 已知限制

1. `Occupancy` 目前**只入库、不参与规则**：没有任何规则的体里出现它（时间比较还缺"当前时刻"绑定）。
   容量/间隔检查仍走 N8 的**自然语言路径**（`check_text` 从题面里用正则取 `[10,20)`），
   即 KB 里的占用窗与 N8 的区间是两条尚未打通的路径。
2. `Occupancy` 的止参数是 String，将来若要参与算术，得在检查器里先做 `"open"`/数值的解析分流。
3. 静态对账只扫 `bench/*.py` 里的 `relation`/`functional` 声明，不扫 `class { ... }` 成员声明，
   也不扫文档示例；类成员签名若漂移不会被这条捕获。
4. D-20 的原始记录保留在 `docs/N11_DESIGN.md` 与 `DEVELOPMENT_LOG.md` 的 N11 节，不回改历史。

## 8 为什么没顺手做更多

- 没有把 N8 的容量检查改为从 KB 读 `Occupancy`：那要新增"区间读取 + 半开语义 + 止未知即拒绝"的
  一整套，属于独立单元，混进来会让这次修复无法单独验证。
- 没有用国标谓词重写 B3/B4 夹具（漂移率问题），同上。
