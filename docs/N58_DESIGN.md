# N58 设计：缺方向时，把「缺哪一格」说清（D-73）

> **N59 起口径已变（本文按当时状态保留，勿据此判断现状）**：`direction` 已从 `NEEDS_LIBRARY` 移入 `SUPPLIABLE_FACT`——**能补了**，补的是 `Travels/3` 事实、只活在会话快照。本文 §6 第 1 条与 §7 第 1 条（「方向可以补了」不能说）自 N59 起作废，见 `docs/N59_DESIGN.md`。

> 本文档的写作顺序要如实交代：**本轮是先改代码、后补设计**（N58 的第一版是「题库加三题 + 把 refuses 变成 clarify」，边跑边改，设计文档在测试全绿后才落盘）。§9 把这条偏差连同三处返工一起写清楚了。后续单元仍按「先设计后编码」走。

## §1 问题

N57（D-72）让「按方向计」从题面说出来就能生效。生效的代价是拒判变多：库里只要有一列车没写 `Travels/3`，整题就没法按方向算。

| 场景 | N57 改后行为 | 问题 |
|---|---|---|
| `BC 区段容量 2，按方向计，是否超容量？`（T1 有方向、T2 没有） | `NOT_APPLICABLE`，`note` = 「按方向计容量，但有段方向未知；不猜方向、也不混算双向」 | 不说是哪一段；`missing` 为空，用户拿到的是一个**无法作答的拒判** |
| 同一问句落到 `ask_json` | `action=clarify`，但 `clarify=[]`，正文只有「本次不作答」 | 拒判等于「拒绝服务」，不是「请你补一句」 |
| 题库新增 `dir-cap-03`（就是上面这条问句） | `clarify_actionable_rate` 从 1.0 掉到 **0.963（26/27）** | 指标第一次抓到了「拒判不可行动」这件事 |

`clarify_actionable_rate` 掉下来不是指标坏了，是指标**起作用了**：它登记的正是「拒判之后能不能问出一句人能答的话」。

## §2 根因

| # | 根因 | 证据等级 | 位置 |
|---|---|---|---|
| R-a | 两个码 `direction_unknown` / `direction_malformed` 从未登记进 `CODE_POLICY` | E2（实测：`action_for({"direction_unknown"})` 返回 `explain`） | `src/tfm/explain/policy.py` |
| R-b | 未登记的码 → `action_for` 返回 `explain` → 但该结论没有可解释的正文 → 落到 `answer.py` 的兜底 `Answer("refuse", "本次不作答")` | E3（代码阅读）+ E2（实测 `clarify=[]`） | `answer.py:414` 一带 |
| R-c | 四个拒判点（容量 × 库窗/题面窗、间隔 × 库窗/题面窗）构造 `CheckResult` 时**没传 `missing`**，`note` 也不点名 | E2（`r.missing == ()`） | `src/tfm/check/kb.py` |
| R-d | 即使说了槽位，`direction` 也不在 `SUPPLIABLE` 里——真去补会抛裸 `ValueError`，**不落 reject 记录** | E2（`SupplyRejected` 未触发，抛的是 `ValueError`） | `src/tfm/llm/dialog.py:299` |

## §3 决策 D-73

| 编号 | 决策 | 理由 |
|---|---|---|
| R1 | 四个拒判点都挂 `missing=(_slot("direction", section, "…属于上行还是下行", label="…区段的 …"),)` | 拒判必须给出一句人能答的话；一个槽位对应一段，不缺的不问 |
| R2 | `note` 里点名：「但有段方向未知（T2 第 1 段）」；多段用「、」连接 | 正文与槽位指向同一列车，用户不必对照两份材料 |
| R3 | `CODE_POLICY` 登记两码，动作都是 `clarify`，各给一条建议动作（`direction_malformed` 的建议是「改写成 up/down」，不是「补一条」） | 缺数据该问人，不该假装「解释一下就完了」 |
| R4 | `PRECEDENCE` 里排在 `same_train_overlap` 之后、`kb_disagrees` 之前 | 同车自重叠是「数据自己打架」，更硬；`kb_disagrees` 只是依据提示，更软 |
| R5 | `direction` 进 `NEEDS_LIBRARY`（**不是** `SUPPLIABLE`） | 「T2 是上行」得落成一条 `Travels/3` 事实；补全层只会往题面追加一句陈述，检查层不读中文里的方向。能问、不能代劳 |
| R6 | 该分支的拒收从裸 `ValueError` 改为 `SupplyRejected("needs_library", …)`，并把 `needs_library` 加进 `SUPPLY_REJECTS` 闭集 | 拒收也是对话的一部分：要落一条 reject 记录，下一轮还能接着答同一格 |
| R7 | 题库加 3 题（`dir-cap-01/02/03`），90 → **93**（66 可判 / 27 不可判） | 01/02 是一对：同一组数据、同一句「按方向计」，只改容量，结论一正一反——证明「按方向 ≠ 放水」；03 是缺一格 |
| R8 | 快照重生成（93 行），所有与分母绑定的断言同步更新 | 分母变了，所有比率都会变；不更新就是假装没变 |

## §4 影响面

| 文件 | 变化 |
|---|---|
| `src/tfm/check/kb.py` | 686 行；四处拒判加 `missing`，`note` 点名；`proof` 增 `missing_direction` / `malformed_direction` |
| `src/tfm/explain/policy.py` | 94→96 行；`CODE_POLICY` 加 2 码（各带建议动作），`PRECEDENCE` 插 2 位 |
| `src/tfm/llm/dialog.py` | 382 行；`NEEDS_LIBRARY` 加 `direction`；`SUPPLY_REJECTS` 加 `needs_library` / `needs_caliber`；两条「改库/改口径」分支都改成「落一条 reject 记录再抛 `SupplyRejected`」 |
| `src/tfm/bench/verifiable.py` | 738 行；`DIR3` 夹具 + 3 题 |
| `tests/test_n58_direction_missing.py` | 新增，188 行，17 项 |
| `tests/test_verifiable_bench.py` / `test_bench_snapshot.py` / `test_pilot.py` / `test_explain.py` / `test_dialog.py` | 只改与分母、闭集、差额集合绑定的断言 |
| `examples/36_direction_missing.py` | 新增，107 行，6 段 |
| `bench/verifiable_snapshot.json` / `outputs/n37_verifiable.md` | 重生成，93 行 |

指标变化（全部由分母 90→93 引起，不是行为退化）：

| 指标 | N57 | N58 |
|---|---|---|
| 判定正确率 | 1.0（64） | 1.0（66） |
| 拒判正确率 | 1.0（26） | 1.0（27） |
| 幻觉率 | 0.0 | 0.0 |
| 证据完整率 | 1.0 | 1.0 |
| 澄清可行动率 | 1.0（26） | **1.0（27）**（过程中曾掉到 0.963，是这一版修好的） |
| 补全收敛率 | 1.0（6） | 1.0（6） |
| 字面基线判定正确率 | 0.5156（33/64） | **0.5152（34/66）** |
| 坏桩转述保真率 | 0.7111（64/90） | **0.7097（66/93）** |

## §5 为什么不是「把 direction 加进 SUPPLIABLE」

看起来最省事的做法：既然要问方向，就让它可补。试过的路走不通——

- 补全层的机制是「往题面追加一句陈述」，再由检查层去读。追加一句「T2 是上行」，检查层从中文里读不出方向：它只认 `Travels/3` 事实。
- 更糟的是「半通」：接受这句、但检查层读不到，就会变成「用户答了、系统还在问同一格」——比明确拒收更糟。
- 所以 `direction` 放在 `NEEDS_LIBRARY`（与 `occupancy` 同类）：能问清、明说不代劳。**这条限制写进 §6，也写进 §7 的「不能说的话」。**

## §6 已知限制

1. **方向不能靠补一句话消掉**：`direction` 不在 `SUPPLIABLE` 里，用户照答会收到 `needs_library` 拒收。要真补，得改事实库（加 `Travels/3`）。
2. **只点名、不排序**：多列车同时缺方向时，槽位按段标签字典序给出，不区分「哪列车更关键」。
3. **`direction_malformed` 只认 `up` / `down`**：其它写法（`上行`、`UP`、`上行方向`）一律算写坏，不去猜。
4. **题面自带窗 + 按方向仍拒判**（N57 的既有边界）：题面的窗没有方向字段，本层不猜；这条在 N58 没有改动。
5. **快照 schema 没有升级**：`SNAPSHOT_SCHEMA` 仍是 5——`slots` 字段本来就在，方向槽位只是多了一种取值。
6. **没有对照实验**：本文档所有数字来自本机单线程跑，未做多次重复或机器间对比。
7. **只覆盖「某车没写」「某车写坏」两种缺失**：`Travels` 重复声明、同一列车两个方向、方向与占用窗矛盾，都没有题。

## §7 不能说的话

1. 不能说「方向可以补了」——能问、不能补。
2. 不能说「六指标没变」——否决/幻觉/证据率数值没变，但**分母从 90 变成 93**；字面基线与坏桩的比率都变了。
3. 不能说「题库覆盖了方向缺失的所有形态」——只覆盖「某列车没写」「某列车写坏」两种；`Travels` 重复声明、方向与占用窗矛盾都没题。
4. 不能说「拒判都点得名」——只有方向这一类点了名；`abs-01`（缺容量）之类点的是「缺哪个量」，不是「哪一段」。
5. 不能说「澄清一律可行动」——`clarify_actionable_rate` 只统计「槽位有名字、有问句」，不代表用户答了就能收敛（方向就答不动）。
6. 不能说「性能优化了」——本轮没做任何性能工作。

## §8 下一步

1. 真模型对照的前置仍未拍板（`docs/N42_DESIGN.md` §8）：比「转述保真度」还是「判定正确率」。
2. 库路径与文本路径合并（`read_windows` 认窗形态）须先定 `Occupancy/4` 的取值域（`docs/N44_DESIGN.md` §7）。
3. 「题面给部分车、库补其余车」要不要做（`docs/N45_DESIGN.md` §8）。
4. 是否实现「按车合并包络」（N51 设计 §4 方案 A）。
5. 若要让 `direction` 真能补：需要一条「把中文方向落成 `Travels/3` 事实」的通道——这是一个新层，不是一个开关。

## §9 实现后回填：偏差与返工

| # | 偏差 | 处理 |
|---|---|---|
| 1 | **顺序反了**：先改代码、跑出 7 个 FAILED，才写这份设计 | 如实记在文首；本文档是在实现之后回填的，§3 的 R1–R8 有一部分是「实现完之后回头命名的」 |
| 2 | 首跑 `clarify_actionable_rate` 掉到 0.963（26/27），发现 `action=refuse`、`clarify` 空 | 顺藤摸到 `CODE_POLICY` 缺两码（§2 R-a/R-b），才有 R3/R4 |
| 3 | 修完槽位后测试 7 红，逐条都是**分母变了**：93 题、66/27、基线 0.5152、坏桩 0.7097、`dir-cap-03` 要登记进不可判集合 | 只改绑定数字的断言，不动判定逻辑；每处都加注释说明「是分母在变」 |
| 4 | `SupplyRejected` 没被触发——发现 `not can_supply` 那条分支抛的是裸 `ValueError`，拒收不落记录 | 才补出 R6（改抛 `SupplyRejected`、`needs_library` 进闭集） |
| 5 | 示例第 1 段第一版拿**改后**的 `note` 当「改前」展示，正文自相矛盾（一边说「一个车名都没有」，一边印着「T2 第 1 段」） | 改为照抄 D-72 版本的字面量 `OLD_NOTE`，并显式标注「原文照抄」 |
| 6 | 槽位问句多一个空格（「T2 第 1 段 属于…」） | 去掉空格，四处统一为「…段属于上行还是下行」 |
| 7 | 测试文件首版用 `windows={"T1": [(0,10)]}`，`_segments_from_question` 期望 `Interval` | 改为 `Interval(0, 10, lc=True, rc=False)` |
| 8 | **自检抓出**：`direction_malformed` 只有 2 元组（没有建议动作），与本轮自己说的「各给一条建议」不符 | 补第三元素；建议动作为「把这列车在该区段的方向改写成 up 或 down」 |
| 9 | **自检抓出**：`SupplyRejected` 抛在 `try` 之外，`turns` 里没有 `reject` 记录——「拒收落记录」这句话其实没做到 | 改法：构造异常 → `turns.append(exc.as_dict())` → 抛出；同时把 `NEEDS_CALIBER` 那条老分支也改成同一形状（新增理由码 `needs_caliber`） |
