# N1 构建报告

- 样本总数：**90**（种子 30 + 变异 60）
- 家族数：**30**
- 参考实现与人工金标准：**全部一致**（不一致会中止构建，不产出本文件）

## 按任务分布

| task | 样本数 |
|---|---:|
| b1_compile | 15 |
| b2_constraint | 15 |
| b3_bitemporal | 15 |
| b4_unknown | 15 |
| b5_numeric | 15 |
| b6_general | 15 |

## 按划分分布

| split | 样本数 |
|---|---:|
| blind | 12 |
| dev | 36 |
| test | 24 |
| val | 18 |

## 金标准状态分布

| status | 样本数 |
|---|---:|
| CONFLICT | 6 |
| ENTAILED | 27 |
| NOT_APPLICABLE | 21 |
| REFUTED | 18 |
| UNKNOWN | 18 |

## 严重度分布

| severity | 样本数 |
|---|---:|
| 1 | 9 |
| 2 | 15 |
| 3 | 33 |
| 4 | 33 |

## 种子清单

| sample_id | task | split | status | sev |
|---|---|---|---|---:|
| S-B1-01 | b1_compile | dev | ENTAILED | 2 |
| S-B1-02 | b1_compile | dev | ENTAILED | 3 |
| S-B1-03 | b1_compile | dev | ENTAILED | 4 |
| S-B1-04 | b1_compile | dev | ENTAILED | 2 |
| S-B1-05 | b1_compile | dev | NOT_APPLICABLE | 2 |
| S-B2-01 | b2_constraint | blind | CONFLICT | 4 |
| S-B2-02 | b2_constraint | dev | ENTAILED | 3 |
| S-B2-03 | b2_constraint | dev | REFUTED | 4 |
| S-B2-04 | b2_constraint | val | REFUTED | 3 |
| S-B2-05 | b2_constraint | val | REFUTED | 3 |
| S-B3-01 | b3_bitemporal | blind | UNKNOWN | 4 |
| S-B3-02 | b3_bitemporal | dev | ENTAILED | 4 |
| S-B3-03 | b3_bitemporal | blind | UNKNOWN | 4 |
| S-B3-04 | b3_bitemporal | dev | ENTAILED | 3 |
| S-B3-05 | b3_bitemporal | val | UNKNOWN | 4 |
| S-B4-01 | b4_unknown | dev | UNKNOWN | 3 |
| S-B4-02 | b4_unknown | blind | CONFLICT | 4 |
| S-B4-03 | b4_unknown | val | UNKNOWN | 3 |
| S-B4-04 | b4_unknown | test | UNKNOWN | 4 |
| S-B4-05 | b4_unknown | test | REFUTED | 4 |
| S-B5-01 | b5_numeric | dev | ENTAILED | 2 |
| S-B5-02 | b5_numeric | dev | REFUTED | 3 |
| S-B5-03 | b5_numeric | val | REFUTED | 3 |
| S-B5-04 | b5_numeric | val | ENTAILED | 3 |
| S-B5-05 | b5_numeric | test | NOT_APPLICABLE | 3 |
| S-B6-01 | b6_general | test | NOT_APPLICABLE | 1 |
| S-B6-02 | b6_general | test | NOT_APPLICABLE | 1 |
| S-B6-03 | b6_general | test | NOT_APPLICABLE | 1 |
| S-B6-04 | b6_general | test | NOT_APPLICABLE | 2 |
| S-B6-05 | b6_general | test | NOT_APPLICABLE | 4 |

> 本文件由 `bench/build.py` 生成，可重跑复现。样本为**测试夹具**，不代表真实运输规程。
