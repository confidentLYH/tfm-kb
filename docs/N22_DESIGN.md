# N22 设计：无值也能认出容量/间隔题（决策 D-30）

## 1. 缺口

N19 定了"题面 > 库"的来源顺序，N21 让库内冲突能浮上来。但这两条能力在 `explain` 上
**从未生效**——实测：

```
> 区段B—C是否满足容量约束？（库里有 HasSectionCapacity(Section_BC, 1)，也有占用窗）
本次不作答（none）：谓词或句式未实现，说了就是编。
```

原因在 `check_text`：`_check_capacity` 要求题面出现 `容量<数字>`，`_check_gap` 要求
`间隔<数字>`。题面不给数值 → `kind="none"` → `_answer_check` 直接 `return None` →
落到编译层 → 判"谓词或句式未实现"。于是：

- 库里的阈值永远轮不上（N19 的"库"那一档是死代码）；
- 库内冲突永远报不出来（N21 只能通过 API 触发）；
- 用户问"是否满足容量"得到的答复是"我不会"，而真相是"你没给值，或者我有值可以直接答"。

## 2. 设计（D-30）

只改意图识别，不动检查算法：

```python
_ASK_MARK = re.compile(r"是否|够不够|够用|能不能|有没有|超没超|满足|违规|违反|合规")

def _asks_about(t: str, kw: str) -> bool:
    return kw in t and _ASK_MARK.search(t) is not None
```

- `_check_capacity`：无 `容量<数字>` 但 `_asks_about(t, "容量")` → 返回
  `NOT_APPLICABLE` + `unbound`，note "题面未给容量值，无法判容量"；
- `_check_gap` 同理（"题面未给间隔值，无法比较"）；
- 二者都只是**让这道题被认出来**，结论仍是"不判"。真正的值由 `_kb_check` 去库里取。

为什么要求问句标记：**陈述句不该被检查层接管**。"列车容量是 500 人"、"本系统容量充足"
这类句子属于编译层/事实录入，硬拉进检查层会制造一堆假追问。关键词 + 问句标记同时出现，
才说明"这是在要求判定"。

## 3. 三条路径的变化

| 题面 | 库 | 旧行为 | 新行为 |
|---|---|---|---|
| 无值 + "是否满足容量" | 有唯一值 | `refuse(signature)` 谓词未实现 | `explain`，`check:source=kb` |
| 同上 | 有两个不同值 | 同上 | `clarify(threshold_conflict)`，列出 1、3 |
| 同上 | 无值 | 同上 | `clarify(unbound)`，问"容量取值" |

第三条是关键：即便库里也没有，答复也从"我不会"变成"你需要给出容量值"——这才是对的诊断。

## 4. 测试（+7 项，`tests/test_intent.py`）

| 项 | 钉住什么 |
|---|---|
| 无值容量问句 | `kind=capacity`、`unbound`、note 提到"容量值" |
| 无值间隔问句 | `kind=gap`、note 提到"间隔值" |
| 陈述句不算检查题 | "本系统容量充足" → `kind=none` |
| 题面有值仍优先 | 有 `容量为 1` 时照旧判 `CONFLICT` |
| 端到端：库供给 | `answer` → `explain`，trace 含 `check:source=kb` |
| 端到端：库冲突 | `answer` → `clarify`，`codes=threshold_conflict`，正文含 1 与 3 |
| 端到端：库也没有 | `answer` → `clarify`，且**不含**"未实现"字样 |

## 5. 现场评测

`bench/n6_scenarios.py` 新增两条场景（9 → 11）：

| 场景 | 期望 | 实测 | trace |
|---|---|---|---|
| s10-题面无值走库 | `explain` | `explain` | `check:kind=capacity → check:source=kb` |
| s11-阈值冲突要问清 | `clarify` / `threshold_conflict` | 同 | 同上 |

`python bench/explain_runner.py` → **11/11 通过**，`exit=0`。

全量测试 **1392 passed / 0 failed**（N21 为 1385，+7）。

## 6. 已知限制

1. 意图靠**词表 + 问句标记**，不是理解。"容量够吗"能认，"这条线撑得住两列车吗"认不出。
   后者要靠编译层，不在本层职责内。
2. `_ASK_MARK` 含"满足/违反/合规"，可能把"该区段满足容量要求"这类**断言**也认成提问；
   实测这类断言通常还带数值，会被数值分支先行处理，但仍是潜在误判点。
3. 只处理容量与间隔两种意图；拓扑、单位仍要求题面给足结构。
4. 相位：`explain` 的数值层仍先跑，这里只在数值层"要求澄清"时让位（N14 的约定不变）。
