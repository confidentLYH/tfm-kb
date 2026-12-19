# N18 设计：间隔检查改全跨车对（决策 D-26）

> 一句话：N17 的间隔检查只比较"按起点排序后的相邻段"。嵌套布局下这会**漏判**，
> 而漏判产出的是 `ENTAILED`（"都合规"）这种确定的错答案。

## 1 缺口

N17 的实现：

```python
seq = sorted(segs, key=start)
for a, b in zip(seq, seq[1:]):
    if a.train == b.train: continue
    actual = b.start - a.end
```

看布局：

| 列车 | 窗 |
|---|---|
| T1 | `[10,30)`（把整段占住） |
| T2 | `[12,14)` |
| T3 | `[16,18)` |

排序后是 T1、T2、T3，只比较 (T1,T2) 与 (T2,T3)。**T1 与 T3 从不"相邻"**，于是这一对根本
没被比较，而 T1 覆盖了 `[10,30)`、T3 在 `[16,18)` 进来——两车实际交叠 14 个时间单位，
结论却是 `ENTAILED`。

第二个问题：`actual = b.start - a.end` 在"先给晚段、后给早段"时符号会翻，距离算错。

## 2 设计（决策 D-26）

`check_gap_kb` 改为**全部跨车段对**：

```python
for i, a in enumerate(seq):
    for b in seq[i+1:]:
        if a.train == b.train: continue      # D-25 不变
        actual = (b.start - a.end) if b.start >= a.start else (a.start - b.end)
```

- 比较集合：`C(n,2)` 里去掉同车对，`compared` 记实际比较数；
- `actual` 与两段在库里的先后无关（顺序无关性有专门测试）；
- 交叠时 `actual` 为负，必然违规——这符合物理含义（两车同时占着同一区段）；
- 证明里新增 `pairing: "all-cross-train"`，让报告能自证用的是哪一种比较口径。

规模代价：`n` 段是 `O(n²)`。当前区段级段的量级是"个位数到十几"，可接受；
真要上量，应先按起点排序做扫描线，而不是留着漏判。

## 3 测试（`tests/test_gap_pairs.py`，6 项）

| 测试 | 钉住什么 |
|---|---|
| `test_nested_segments_are_compared` | 嵌套三车比较 3 对，含 `T1#1–T3#1` |
| `test_overlap_shows_negative_gap` | 交叠时 `actual = 16-30 = -14`（负数如实报） |
| `test_disjoint_cross_train_pairs_pass` | 三车两两都 ≥2 → `ENTAILED`，`compared=3` |
| `test_same_train_pairs_are_still_skipped` | D-25 未变：同车交叠也不比 |
| `test_distance_is_order_independent` | 换库内顺序，`actual` 不变 |
| `test_two_train_adjacent_still_flagged` | 常规两车紧邻仍 `REFUTED` |

`tests/test_multi_segment.py::test_multi_segment_mixed_trains` 同步更新为新口径
（`compared` 由 1 变 2，因为 T1#1 与 T2#1 也要比）。

## 4 真实结果

`bench/check_runner.py` §7 扩到 5 行：

| 情形 | 判定 | 明细 | 期望 | 结论 |
|---|---|---|---|---|
| 同车两段交叠，容量 1 | `CONFLICT` | peak=2 | CONFLICT / peak=2 | ✅ |
| 同车两段相接，容量 1 | `ENTAILED` | peak=1 | ENTAILED / peak=1 | ✅ |
| 同车分段间隔 0，要求 2 | `ENTAILED` | compared=0 | 不比较同车 | ✅ |
| 混编 T1#2 → T2#1 间隔 1 | `REFUTED` | compared=2 | REFUTED / 比 2 对 | ✅ |
| 嵌套 A[10,30)/B[12,14)/C[16,18) | `REFUTED` | compared=3 | REFUTED / 含 A–C | ✅ |

**5/5**。

| 项目 | 结果 |
|---|---|
| 全量 `pytest tests` | **1352 passed / 0 failed**（N17 为 1346，+6） |
| 9 个 bench runner | 全部 `exit=0` |
| 4 个示例脚本 | 全部 `exit=0` |
| `check_runner` | B2 15/15；留出 8/8；KB 对照 3/3；端点探针 `NOT_APPLICABLE`；投影 5 行；读窗 4/4；多段 5/5 |
| G2 三配置 / 漂移率 | 56.67 / 50.00 / 36.67 %、82.35%（未变动） |

## 5 已知限制

- 复杂度 `O(n²)`，未做扫描线优化；单区段段数到几百时会变慢。
- 仍不分上下行：同区段双向占用被视为竞争（与 N17 相同）。
- 间隔阈值仍由调用方给，未从标准条款抽值。
- 交叠（负间隔）与"间隔不足"共用 `space` 诊断码，没有单独区分"交叠冲突"。

## 6 下一步建议

1. 容量/间隔阈值从 T/ITS 0293 条款抽成事实（这是手册反复强调的"标准可执行"）。
2. 给占用窗加方向，容量按方向算，间隔只比同向。
3. 段数上去后把 `O(n²)` 换成扫描线。
