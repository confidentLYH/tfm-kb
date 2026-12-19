# N19 设计：阈值来源可审计（决策 D-27）

## 1. 缺口

N13 把容量/间隔检查接进知识库，但数值一直由调用方或题面正则提供：

```python
check_capacity_kb(store, section="Section_BC", capacity=1)   # 这个 1 是谁定的？
```

`1` 在结果里只以 `proof["capacity"] = 1` 出现，**没有来源**。这有两个后果：

- 下游（论文读者、审稿人、别的 AI）会把它当成"标准规定的容量"；
- 缺值时无从区分"确实没这数"和"忘了传"。

手册 §20.7 要求"标准可执行"，但"可执行"的前提是**阈值本身有出处**。这一单元就是把出处做成
一等公民。

## 2. 先说结论：标准里取不到这两个数

做这单元前先查了语料（E1 原文证据，`docs/_sources/` 五份 T/ITS 0293）：

| 检索词 | 命中 | 是什么 |
|---|---|---|
| `HasTrainCapacity` | 0293.1 L510、0293.2 L676 | **列车的容量**（载客/载货） |
| `HasTruckCapacity` | 0293.1 L370 | **货车的容量** |
| `容量`（其余） | 0293.4 L710 | "列车请求变更站台且容量充足时应批准路径调整"，纯定性 |
| `间隔` | 0293.3 L263、L314 | "最大时间 / 最长答复间隔"，属**消息交互**参数 |
| 区段容量数值条款 | **0** | 无 |
| 最小追踪间隔数值条款 | **0** | 无 |

所以"从标准条款抽容量/间隔值"这条路在 T/ITS 0293 上**走不通**，不是实现没做完。
硬凑（把 `HasTrainCapacity` 当区段容量）会造出一个看起来有出处、实则错的数——比没有更糟。

这一条已经固化成测试 `tests/test_limits.py::test_standard_has_no_section_capacity_clause`：
它读 `docs/_sources/*.txt` 断言"有 `HasTrainCapacity`、没有 `HasSectionCapacity(`"。
以后谁想改这个结论，必须先给出新条文，否则测试红。

## 3. 设计（D-27）：四层来源 + 拒判

新增 `src/tfm/check/limits.py`：

```python
CAPACITY_PRED = "HasSectionCapacity"   # 本地扩展，非国标
GAP_PRED      = "HasMinHeadway"        # 本地扩展，非国标

@dataclass(frozen=True)
class Threshold:
    value: float | None      # None = 没有来源
    source: str              # caller | text | kb | none
    note: str                # 人话说明，进 proof

resolve_capacity(store, section, *, explicit=None, text_value=None) -> Threshold
resolve_min_gap (store, section, *, explicit=None, text_value=None) -> Threshold
```

优先级（**调用方 > 题面 > 库 > 无**）：

1. `explicit`——显式 API 参数，最强意图；
2. `text_value`——本次提问里写的数，属上下文；
3. 库事实——`HasSectionCapacity(Section, n)` / `HasMinHeadway(Section, t)`，默认值，最弱；
4. 都没有 → `Threshold(None, "none", why)`。

为什么"调用方 > 题面"：调用方是程序语义，题面是自然语言；两者冲突时以程序为准，才可复现。
反过来的话，同一份代码会被不同措辞的提问改变结果。

**多条事实并存**：一律取 **max**，并在 `note` 里写明"共 n 条，取最大 x"，让下游能复核。
需要说清这个规则的方向，别把它当成"保守"：

| 阈值 | 取 max 的效果 | 是不是"更安全" |
|---|---|---|
| 容量 | 容量更大 → 更少报 `CONFLICT` | **不是**，是更宽松 |
| 间隔 | 间隔更大 → 更多报 `REFUTED` | **不是**，是更严格 |

所以取 max 只是给一个**确定**、可复核的规则，不是安全兜底。真正要求稳妥时应改成
"同区段多条事实即拒判"（列为下一步候选）。

**拒判**：`value is None` 时 `check_*_kb` 返回 `NOT_APPLICABLE` + `("unbound",)`，`note` 写
"容量来源不明：…；不得凭空假定容量"。**绝不**默认 1。

**来源进 proof**：`capacity_source` / `min_gap_source` 与 `capacity_note` / `min_gap_note`
写进 `proof`，同时 `note` 里带一句"（容量来源 kb）"。

## 4. 接口变化

| 调用 | 旧 | 新 |
|---|---|---|
| `check_capacity_kb(store, section=s, capacity=n)` | 必填 `capacity: int` | `capacity: float \| None = None`，另加 `text_value` |
| `check_gap_kb(store, section=s, min_gap=t)` | 必填 `min_gap: float` | 同上 |
| `explain.answer` 容量题 | 正则没命中就 `return None` | 正则没命中先问库；库里也没有才 `return None` |

兼容性：所有旧调用点（`bench/*`、`explain`）改成 `text_value=` 后语义不变——它们本来就是
"题面给的数"。`capacity=n` 的老写法仍然有效，只是来源变成 `caller`。

`explain` 的回落规则没变：库里没值且题面没值 → 仍返回 `None`，交给文本路径，不硬答。

## 5. 测试（13 项，`tests/test_limits.py`）

| 组 | 项 | 钉住什么 |
|---|---|---|
| 优先级 | 4 | caller/text/kb/none 四档各一 |
| 保守取值 | 2 | 多条取 max 且 note 说明条数；别区段的事实不得借用 |
| 拒判与来源 | 5 | 容量/间隔无来源均 `NOT_APPLICABLE`；kb 来源记账；容量 2 装两列车应 ENTAILED（别把"有值"当"必违规"） |
| 语料事实 | 1 | 标准里没有区段容量/最小间隔条款 |
| 边界 | 1 | `explicit` 仍压过库 |

## 6. 真实结果

`python bench/check_runner.py`（E2 实测）：

```
B2 完全正确 15/15；留出集 8/8；KB 路径一致 3/3；端点未知探针 NOT_APPLICABLE；阈值来源 5/5
exit=0
```

报告 §8 的五行：

| 情形 | 阈值 | 来源 | 判定 |
|---|---|---|---|
| 调用方给 2（库里有 1） | 2 | `caller` | ENTAILED |
| 题面给 2（库里有 1） | 2 | `text` | ENTAILED |
| 都没给，库里有 1 | 1 | `kb` | CONFLICT |
| 三处都没有（容量） | — | `none` | NOT_APPLICABLE |
| 三处都没有（间隔） | — | `none` | NOT_APPLICABLE |

全量测试 **1365 passed / 0 failed**（N18 为 1352，+13）。

## 7. 已知限制

1. **这两个谓词是本地扩展**，不计入夹具本体，所以漂移率仍是 82.35%（14/17）。若把它们纳入
   夹具词表，会变成 16/19 = 84.21%——**没有这么做**，因为它们是输入约定，不是被推理的领域知识。
2. 多条事实取 max 只是"确定"，不是"安全"；容量与间隔方向相反，需要时应当改成"多条并存即拒判"。
3. `explain` 仍未支持"容量是多少"这类**取值问句**（只支持"够不够/是否违反"），问值会落到
   文本路径答不上来。这是有意留的边界，不是遗漏。
4. 间隔比较仍是 `O(n²)`；不分上下行；交叠与间隔不足共用 `space` 诊断码（N18 遗留）。
5. 拒判原因是 `unbound`，与"端点未知"共用同一诊断码——查代码时要注意区分 `proof` 里的
   `why` 字段。
