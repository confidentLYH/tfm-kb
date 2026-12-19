# N35 设计：大模型侧的输出契约（决策 D-43）

## 1 问题：本系统此前"只会说人话"

到此为止，系统能给出可信判定、可核对证据、诚实的限制。但这些东西**全部只存在于中文散文里**：

```
余量 1 列（瞬时还剩这么多空位，不等于可加开一列车）
```

上游大模型拿到这段话，能做的最多是复述。一旦它要跨轮引用、要把结论喂给别的工具、要拼装报告，就必须重新解析中文——而**限定语是第一个被丢掉的东西**。结果就是「余量 1」被读成「可以加一列车」。

这不是措辞问题，而是接口问题：判定、证据、限制三样东西，一样都没有以机器可读的形式存在。

## 2 决策 D-43：一次推理，两份输出，同源

| 出口 | 面向 | 内容 |
|---|---|---|
| `answer().text` | 人 | 散文（不变） |
| `answer().detail` | 程序 | `{kind, status, codes, note, proof}` —— 与散文出自**同一个** `CheckResult` |
| `ask_json(q)` | 上游大模型 | 上述两者的合并，外加派生出的 `caveats` |
| `tool_schema()` | 工具注册 | function-calling 定义 |

关键约束：**文本与 detail 不许各写一份**。`detail` 由 `_detail_of(res)` 直接从 `CheckResult` 摊开，散文由 `render_check(res)` 渲染——同一个 `res`，不可能互相矛盾。这条对应项目里反复出现的 D-20 病根（同一语义两处实现）。

## 3 `caveats`：把"不能说的话"机器化

不写死免责声明——写死的声明会和结论脱节（结论变成了"满足"，声明还在说"可能不满足"）。每条 caveat 都挂在一个具体字段上，字段不在就不出现：

| 触发条件 | caveat |
|---|---|
| `capacity` 且 `slack > 0` | 余量是瞬时空位，不等于可加开一列车（加车需整段连续空位） |
| `capacity` 且 proof 有 `as_of` | 按判定时刻计，不是历史峰值 |
| `capacity_source == "text"` | 容量取自题面，不是标准条款 |
| `capacity` 且 `CONFLICT` | 这是容量约束被违反，不是知识自相矛盾 |
| `direction_aware` | 按方向分别计（复线假设），未混算双向 |
| `gap` 且 `compared == 0` | 没有可比的跨车占用对，本次未作比较 |
| `min_gap_source == "text"` | 间隔取自题面，不是标准条款 |
| `gap` 且 proof 有 `as_of` | 时刻只用于裁剪可见事实，不改变比较范围 |
| `min_slack == 0` | 恰好卡在门槛：再紧一点即违规 |
| `status == NOT_APPLICABLE` | 本次未判定：既不是满足也不是违反，**不能当成通过** |
| `codes` 含 `unbound` | 存在取值未知，结论未成立 |
| `action == clarify` / `refuse` | 信息不足未作答 / 已拒答不做猜测 |

其中「未判定≠通过」是整套系统里最危险的一次语义漂移：三值逻辑的 `NOT_APPLICABLE` 一旦被上游当成 `ENTAILED`，所有诚实的拒判都会变成虚假的保证。所以这条**无条件**出现在 caveats 里。

## 4 不做的事（同样重要）

1. **不假装有置信度**。没有概率输出，就绝不输出 `confidence: 0.87`。可信度只通过 `status` / `codes` / `caveats` 表达。
2. **不让模型改写结论**。本层只做结构化，不做"更自然的措辞"——那会把可核验性换掉。
3. **不接管多轮**。`clarify` 只返回缺什么，追不追问是上游的事。
4. **不调用任何模型**。本轮没有任何 LLM 授权，全程零模型调用；因此**不能**声称"提升了大模型回答准确率"。

## 5 实测

| 项 | 结果 |
|---|---|
| 全量测试 | **1541 passed / 0 failed**（1524 + 17） |
| 新增测试 | `tests/test_llm_contract.py` 17 项 |
| 新增示例 | `examples/13_llm_contract.py` |
| G2 三配置 | 56.67 / 50.00 / 36.67 逐位不变（本层不参与判定） |
| 冻结哈希 / 台账 | 未改动 / 17 条、76.47% |

`examples/13_llm_contract.py` 实测四组：

| 问句 | verdict | slack | caveats |
|---|---|---|---|
| BC 容量 3，是否超容量 | ENTAILED | +1 | 不等于可加车；容量取自题面 |
| BC 15 时容量 1 | CONFLICT | −1 | 按时刻计；容量取自题面；不是知识自相矛盾 |
| BC 最小间隔 3，还剩多少 | REFUTED | −11 | 间隔取自题面；恰好/不足（视夹具） |
| ZZ 区段容量 1（库里没有） | NOT_APPLICABLE | — | 不能当成通过；存在取值未知；信息不足 |

严格 JSON 校验通过（`allow_nan=False`，NaN/Inf 一律转 `None`）。

## 6 已知限制

1. **`detail` 只覆盖结构检查路径**（`route=check`）。走守门器（`gate`）与数值层（`numeric`）的答复目前 `detail` 为空，`check` 为 `null`——它们的证明结构不同，未统一。
2. **没有 JSON Schema 文件产出**。`tool_schema()` 只给 function-calling 形态，未导出独立 `.json`。
3. **caveats 是规则表，不是推理**。新增一种检查类型就要手写对应条目，容易漏。
4. **未与任何真实大模型联调**。工具描述、字段命名是否好用，只能靠设计论证，没有实测。

## 7 不能说的话

- ❌「接入了大模型」——本层不调用任何模型，只是给它准备好输入输出。
- ❌「回答准确率提升」——没有 LLM 对照组，也没有评测。
- ❌「置信度」——没有概率输出。
- ❌「所有路径都能机器读」——只有 `route=check` 有 `detail`。

## 8 文件

| 文件 | 改动 |
|---|---|
| `src/tfm/explain/answer.py` | `Answer` 增 `detail` 字段；新增 `_detail_of`；`_answer_check` 三个返回点填 detail |
| `src/tfm/llm/__init__.py` | 包出口 |
| `src/tfm/llm/contract.py` | `ask_json` / `caveats_of` / `dumps` / `tool_schema` |
| `tests/test_llm_contract.py` | 17 项 |
| `examples/13_llm_contract.py` | 结构、机器读、口径切换、幻觉防护、工具定义 |
