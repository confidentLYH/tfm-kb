# N24 设计：第一条改名落地（决策 D-32）

## 1. 这一轮只做一条

N23 台账列了 17 条，其中 `IsSection` 判为 `rename`（标准 `IsTrackSegment`，1 元、主体同为区段）。
N24 就改这一条，理由是它**损失最小**：1 元、无参数类型歧义、无主体争议。改通了再批量做别的。

## 2. 动手前先回原文：标准自己也不一致

| 文件 | 行 | 原文 | 说明 |
|---|---|---|---|
| 0293.1（通用定义） | L768 | `IsTrackSegment(x)：表示x 为轨道区段` | 术语部分的正式名 |
| 0293.4（推理框架） | L714 | `∧IsSection(y)` | 推理示例里用的是 `IsSection` |
| 0293.4 全文 | — | 无 `IsTrackSegment` | 该部分通篇不用术语部分的名字 |

**结论**：本地原来的 `IsSection` 不是凭空造的，它跟的是 0293.4。所以"82.35% 漂移"里混着
标准自身的命名不统一。补齐台账后，本轮按**术语部分（0293.1）**对齐——理由很简单：
术语部分是定义名字的地方，推理部分是举例。

这条事实已固化成测试 `test_standard_series_is_internally_inconsistent`（回原文断言
0293.1 L768 有 `IsTrackSegment`、0293.4 L714 有 `IsSection`、0293.4 通篇无 `IsTrackSegment`）。

## 3. 为什么"改一个类名"就够

`IsSection/1` 不是手写的，是编译器按 §6.2 d) 从 `class Section` **自动生成**的：

```
src/tfm/tsrl/ontology.py:293   self.declare_signature(f"Is{st.name}", (st.name,), kind="category", ...)
```

所以改名只需改类的名字，不需要新增谓词、不需要改规则：

| 位置 | 改前 | 改后 |
|---|---|---|
| `bench/gate_runner.py` `SRC_KNOWN` | `class Section { State(Section, String); };` | `class TrackSegment { State(TrackSegment, String); };` |
| 同上 `functional` | `functional State(Section, String);` | `functional State(TrackSegment, String);` |
| `tests/test_n3_view.py` `SRC` | 同上 | 同上 |
| 实体常量 | `Section_BC` / `Section_XY` | **不变**（题面数据标识，不是本体词） |

## 4. 判据：改名必须"零行为变化"

这不是顺手改个名就完事，必须有可验证的判据，否则无法证明没改坏东西：

| 判据 | 手段 | 实测结果 |
|---|---|---|
| 冻结样本没被动过 | 实算 `bench/samples/*.jsonl` 的 sha256 与 `FROZEN.json` 比对 | `input` ✅ 一致、`gold` ✅ 一致（`5aaef5fc…` / `d2f69f07…`） |
| G2 三配置逐位不变 | 重跑 `g2_runner` | A5 56.67% / A4 50.00% / A3′ 36.67%，FAR 0/18、FRR 0/27、UNKNOWN 18/18 全同 |
| 判定结论没变 | 全量测试 | 1404 passed / 0 failed（N23 为 1402，+2 为新增测试） |
| 台账自洽 | `ingest_runner` 三重自检 | 证据行、元数、覆盖 全部通过 |

**关键点**：能被这样安全地改掉，本身就是"它当初只是名字不同"的证据。反过来，
如果改个名导致数字变了，那说明两者的语义确实不等价，台账该判 `partial` 而不是 `rename`。

## 5. 真实结果

| 指标 | N23 | N24 | 变化 |
|---|---|---|---|
| 同名同元数（`same`） | 3 | 4 | +1 |
| 可改名（`rename`） | 2 | 1 | −1 |
| 语义近似（`partial`） | 2 | 2 | — |
| 真自造（`absent`） | 10 | 10 | — |
| 原始口径漂移率 | 82.35%（14/17） | **76.47%（13/17）** | −5.88 pt |
| 严格口径 | 70.59%（12/17） | 70.59%（12/17） | 不变 |
| 宽松口径 | 58.82%（10/17） | 58.82%（10/17） | 不变 |

**严格/宽松口径不变是正常的**：`same` 加 1、`rename` 减 1，两者都在严格口径内，总数不变。
所以这次改名的意义不在"漂移率降了多少"，而在**证明改名这条路走得通、代价可控**。

## 6. 顺带修掉一个会"假绿"的自检

`check_all.ps1` 第一步原先是：

```powershell
python -u -m pytest tests -q --junitxml=outputs\p2_junit.xml
if (Test-Path outputs\p2_junit.xml) { 读 XML 统计 }
```

问题：`pwsh -File` 子进程里的 `python` 解析到 `D:\dev\miniforge3\python.exe`（无 pytest），
**pytest 根本没跑**，脚本却读到了上一轮遗留的 junit.xml，于是照样打印 `TOTAL=1402 FAIL=0`
和"全部通过"。这是本轮实际撞上的：第一次跑就撞了。

修法（三条同时上）：

1. **先选解释器**：依次试 `$env:DOUBAO_PYTHON` → `python` → `py -3` → 常见 conda 路径 →
   本机沙箱 python（通配发现），用 `import pytest` 逐个筛，都不行就报错退出；
2. **跑之前删旧报告**：`Remove-Item $junit`，杜绝"拿上一轮数字报绿"；
3. **双重确认**：pytest 退出码必须为 0，且 junit 的修改时间必须晚于本轮开始时间。

修完实测：`解释器：…sandbox_runtime…\python.exe`、`TOTAL=1404 FAIL=0`，`exit=0`。

## 7. 已知限制与下一步

1. 只改了一条。`Speed → HasTrainSpeed`（本地自身重复命名）和 `Limit → HasSpeedLimit`
   （主体三方不一致）尚未动，台账里仍是 `rename`/`partial`。
2. 改名只落在**本体声明层**：编译层产出的文本里本来就不含 `IsSection`（类别谓词只在
   查询/规则里用），所以产物文本没变。若将来有规则依赖 `IsSection`，需一并改。
3. 0293.2–0293.5 的谓词仍未纳入台账；0293.4 的 `IsSection` 与 0293.1 的 `IsTrackSegment`
   谁是"正名"，标准未给裁决，本项目按"术语部分优先"处理——这是**约定**，不是标准规定。
4. 下一步建议：`Speed` 合并（收益 1 个谓词，但要动编译层模板与规则体，风险高于本轮）。
