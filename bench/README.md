# bench/ — TSRL-TrafficBench v0.1（N1 评测资产）

**这是尺子，不是模型。** 用来回答三个问题：语义编译对不对、约束有没有被违反、主体在某一时刻有没有资格知道。

设计文档：`docs/N1_DESIGN.md`。构建产物在 `bench/samples/`。

## ⚠️ 数据性质声明

除标注 `standards:0293.4-appendix-a` 的两条规则外，本目录所有样本均为**合成测试夹具**，
**不代表真实铁路运输规程**，不得用于任何生产或安全决策。`source_ids` 中以 `fixture:` 开头者
均为自造夹具。

## 目录

| 文件 | 职责 |
|---|---|
| `schema.py` | 15 字段契约、输入/金标准分离、确定性序列化 |
| `seeds.py` | 30 条人工种子（30 族），金标准人工撰写 |
| `variants.py` | 60 条语义等价变异（加壳 / 标识符替换） |
| `reference.py` | **独立**参考实现，禁止 import `tfm`（测试以 AST 扫描强制） |
| `build.py` | 构建 + 交叉校验 + 冻结哈希 |
| `score.py` | FAR / FRR / 覆盖率 / 选择性风险 + Wilson 区间 |
| `samples/input.jsonl` | 模型可见（无 `gold_*`） |
| `samples/gold.jsonl` | 金标准（评分时才加载） |
| `FROZEN.json` | 两份文件的 sha256、样本数、家族数 |
| `build_report.md` | 分布统计与种子清单 |

## 用法

```bash
python bench/build.py                 # 重建（不一致即中止，不写冻结文件）
python -m pytest tests/test_bench_contract.py -q   # T1–T10 自检
python bench/score.py pred.jsonl bench/samples/gold.jsonl
```

`pred.jsonl` 每行：`{"sample_id": "...", "verdict": "ENTAILED|REFUTED|UNKNOWN|CONFLICT|NOT_APPLICABLE|TIMEOUT"}`。

## 输入格式约定

```
fact Occupies(T1, Section_BC, 10.0);   ← 可选：TSRL 事实块，每行一条
fact Occupies(T2, Section_BC, 18.0);

区段容量为 1，两者是否冲突？            ← 空行之后是自然语言问题
```

没有事实块时，整段即问题（B1/B3/B4/B5/B6 多数如此）。

## 如何新增一条样本

1. 在 `bench/seeds.py` 用 `_seed(...)` 追加，`sid` 形如 `S-B3-06`；
2. 在 `SPLIT_MAP` 给新族分配 `dev/val/test/blind`；
3. `case` 写结构化前提（参考实现据此独立重算）；
4. 跑 `python bench/build.py`：若参考实现与人工金标准不一致，构建会**中止**并列出差异，
   此时必须先裁决谁错，把结论写进 `gold_note`，**不得直接改 gold 去迁就实现**；
5. `python -m pytest tests/test_bench_contract.py -q`。

## 变异策略（本轮）

只做**语义等价**变异：`context`（加无信息量外壳）与 `rename`（T1→T7、Section_BC→Section_XY）。
错误变异的负载由 B3/B4 的 10 条种子承担（未来信息、主体越权、缺观测、矛盾来源、废弃规则、未见组合）。
扩到 300 条时按 `docs/N1_DESIGN.md` §12 的 V1–V6 系统生成。

## 指标口径

- **FAR 错放率** = 被放行的不合规 / 全部不合规（`REFUTED`）
- **FRR 误拒率** = 被拒或不必要澄清的合规 / 全部合规（`ENTAILED`）
- **覆盖率** = 给出确定结论（`ENTAILED`/`REFUTED`/`CONFLICT`）/ 全部
- **选择性风险** = 确定结论里的错误 / 确定结论
- 分母为 0 一律返回 `None`（NA），**不得记作 0**——全拒答不是完美。

## 已知限制

1. 金标准与参考实现由同一作者完成，独立性有限（`N1-R2`）；已用"先写 gold、再跑 reference、差异书面裁决"缓解。
2. 30 条样本量只够冒烟，不足以支撑显著性结论；扩量需先看误差分布。
3. 仅轨道交通单域；跨方式迁移不在 v0.1 范围。
4. B1 的"内容正确性"需要 TSRL 解析器参与比对（N2/N4），本基准只提供金标准原子。

## 运行入口一览（N1–N7）

| 脚本 | 覆盖 | 产出 |
|---|---|---|
| `python bench/build.py` | 构造 90 样本 / 30 族，交叉校验 + 冻结哈希 | `samples/*.jsonl`、`FROZEN.json`、`build_report.md` |
| `python bench/gate_runner.py` | B3+B4（30 条）走 N2 守门器 + N3 视图 | `outputs/n3_report.md`、`n3_preds.jsonl` |
| `python bench/compile_runner.py` | B1（15）+ 编译留出集（10） | `outputs/n4_report.md`、`n4_detail.json` |
| `python bench/numeric_runner.py` | B5（15）+ 数值留出集（7，答案手算） | `outputs/n5_report.md`、`n5_detail.json` |
| `python bench/check_runner.py` | B2（15）+ 结构检查留出集（8） | `outputs/n8_report.md`、`n8_detail.json` |
| `python bench/explain_runner.py` | N6 端到端 8 场景（解释/澄清/拒答） | `outputs/n6_report.md`、`n6_detail.json` |
| `python bench/property_runner.py` | N9：三性质检验（P1 泄漏 / P2 闭包 / P3 安全） | `outputs/n9_report.md`、`n9_detail.json` |
| `python bench/g2_runner.py` | G2：A5 vs A4 vs A3′ 全 90 条（含 A4 归因段） | `outputs/g2_report.md`、`g2_detail.json` |
| `python bench/semantics_runner.py` | N10：90 条 A5 产出统一为 `Claim`，统计失败构成 | `outputs/n10_report.md`、`n10_detail.json` |
| `python bench/ingest_standard.py` | N11：从标准正文抽谓词定义（写 `bench/standards/*.jsonl`） | 无（生成输入） |
| `python bench/ingest_runner.py` | N11：国标词表 vs 本地词表对照 | `outputs/n11_report.md`、`n11_detail.json` |

留出集不在 `samples/` 里、也不进冻结哈希——它们是**写模板时没看过**的句子，
单独报分才有意义（`heldout_compile.py` / `heldout_numeric.py`）。

## 改名变异的一个坑（N4 实测）

`rename` 变异必须同时改**题面里的中文写法**（`区段 B—C` → `区段 X—Y`），否则金标准里的
`Section_XY` 和题面里的 `B—C` 指向两个实体。N1–N3 阶段评测链路吃的是 `case` 生成的 TSRL，
中文只是注释，所以这个洞一直没被踩到；N4 第一个"必须读中文"的模块把它翻了出来。
`variants.SURFACE` 就是为此加的。
