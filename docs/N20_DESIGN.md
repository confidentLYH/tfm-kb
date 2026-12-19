# N20 设计：占用窗的方向（决策 D-28）

## 1. 缺口

`Occupancy(Train, Section, From, To)` 只说"占了这段"，**没说是往哪个方向走**。后果是两类假结论：

| 场景 | 旧实现 | 真实情况 |
|---|---|---|
| 上行 T1 与下行 T2 在 `[10,20)` 同时占用，容量 1 | `CONFLICT`（峰值 2） | 复线上各占一条轨道，**够用** |
| 上行 `[10,12)`、下行 `[12.5,14)`，要求间隔 2 | `REFUTED`（间隔 0.5） | 反方向不构成追踪，**不违规** |

这两条都不是"精度不够"，是**答错**。它们和 D-26 的嵌套漏判属于同一类：模型的近似造成的
确定性错误。

## 2. 为什么不改 `Occupancy/4` 为 5 元

改成 `Occupancy(Train, Section, Dir, From, To)` 看起来最直接，但代价是：

- 题面文本变了 → `bench/samples/input.jsonl` 全量重建 → `input_sha256` 变；
- 金标准与 `gate_runner` 的 30 条夹具全部要改 → N7 的 G2 三配置（56.67/50.00/36.67%）
  和漂移率全部作废，需要重跑整套对照。

方向是**附加事实**，不是窗的属性。用一个独立谓词承载，就把"给窗加维度"降级成"多一条事实"，
不动任何冻结产物。

## 3. 设计（D-28）

新增 `src/tfm/knowledge/direction.py`：

```python
DIRECTION_PRED = "Travels"        # Travels(Train, Section, "up" | "down")
UP, DOWN = "up", "down"
direction_of(store, train, section) -> str | None
directions(store, train) -> dict[str, str]
classify(store, segs) -> (by_dir, unknown)
```

四条约定：

1. **默认关闭**：`check_capacity_kb(..., direction_aware=False)`、`check_gap_kb(...)` 同理。
   默认路径的代码、`proof` 里的既有字段一字不改（只多一个 `direction_aware: False`），
   所以 N18 的 15/15、8/8、3/3、5/5 全部保持。
2. **复线假设**：开启后容量**按方向分别**计峰值、间隔**只比同方向**。这是假设，不是标准——
   `proof` 里写 `assumption: "per-direction（复线假设）"`，不允许下游当成铁路通则。
3. **缺方向即拒判**：任一段没有 `Travels` 事实 → `NOT_APPLICABLE` + `direction_unknown`；
   方向值不在 `{up,down}` → `direction_malformed`。不猜、也不退回"混算双向"。
4. **单线不做**：双向共用一条轨道的情形本层不支持，必须 `direction_aware=False`
   （那正是旧行为：双向一起算）。这条写进限制，不假装覆盖。

## 4. 接口

| 函数 | 新增参数 | 默认 | 行为变化 |
|---|---|---|---|
| `check_capacity_kb` | `direction_aware: bool` | `False` | 关闭时与原实现等价；开启时 `proof` 增 `peak_by_direction` / `assumption` |
| `check_gap_kb` | `direction_aware: bool` | `False` | 开启时 `proof["pairing"]="per-direction（复线假设）"`，`compared` 只计同方向对 |

`explain` 未接：题面里没有可靠的方向表述（"上行/下行"字面出现率低，靠正则抠等于编造）。
这一条留作下一步，别在 `explain` 里加半吊子的方向识别。

## 5. 测试（12 项，`tests/test_direction.py`）

| 组 | 项 | 钉住什么 |
|---|---|---|
| 读方向 | 3 | 正常读取；缺失为 `None`；非法值 `upward` 不被猜成 `up` |
| 分组 | 1 | `classify` 按方向分桶，缺方向的段进 `missing` |
| 默认关闭 | 1 | 一上一下同时占用仍 `CONFLICT`、峰值 2（旧行为不变） |
| 开启后容量 | 4 | 双向各 1 条 → ENTAILED；同向 2 条 → CONFLICT；缺方向 → 拒判；非法值 → `direction_malformed` |
| 开启后间隔 | 3 | 反方向不算追踪（旧实现 REFUTED → 新 ENTAILED）；同方向仍抓 0.5；缺方向拒判 |

## 6. 真实结果

`python bench/check_runner.py`（E2 实测）：

```
B2 完全正确 15/15；留出集 8/8；KB 路径一致 3/3；端点未知探针 NOT_APPLICABLE；阈值来源 5/5；方向 6/6
exit=0
```

报告 §9 六行：

| 情形 | 判定 | 明细 |
|---|---|---|
| 一上一下同时占用，容量 1（默认） | CONFLICT | peak=2（旧行为不变） |
| 同上，开启方向 | ENTAILED | 每方向 1 |
| 同向上行两列车交叠，容量 1 | CONFLICT | up=2 |
| 反向相邻 0.5，要求 2（默认） | REFUTED | compared=1 |
| 同上，开启方向 | ENTAILED | compared=0 |
| 开启方向但缺方向事实 | NOT_APPLICABLE | `direction_unknown` |

全量测试 **1377 passed / 0 failed**（N19 为 1365，+12）。

## 7. 已知限制

1. **复线假设**：开启方向就等于假设上下行各有一条独立轨道。单线铁路必须关掉，否则会漏报
   真实冲突——这是"开关默认关"的另一个理由。
2. `Travels` 是本地扩展谓词，**未纳入夹具词表**，漂移率仍 82.35%（14/17）。若纳入将升到
   15/18 = 83.33%，没有这么做，理由同 N19：它是输入约定，不是被推理的领域知识。
3. `explain` 不识别方向，题面里写"上行"也不会被解析——现在只能通过 API 调用。
4. 方向只有 `up`/`down` 两值；环线、支线、双向联络线不在此模型内。
5. 间隔比较仍是 `O(n²)`（现在按方向各跑一遍，最坏更慢一点，量级不变）。
