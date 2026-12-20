# N92 文献快照：交通领域大模型的幻觉风险与可验证推理（2026-12-20）

> 说明：本文件只记录本轮检索到、并在搜索片段中能直接核对到的观点与原话摘要；**未逐篇精读全文**，外推结论均标明「本系统映射」。检索入口：Tavily（英文）+ 秘塔学术（中文）；原始结果在 `outputs/lit_n92_a.md` ～ `lit_n92_d.md`。

## 1. 检索到的核心证据（按主题）

### 1.1 幻觉不是靠“提示词”能消除的，需要模型外的校验

- **《Hallucination is Inevitable: An Innate Limitation of Large Language Models》**（arXiv:2401.11817）：把幻觉定义为「可计算 LLM 与可计算真值函数之间的不一致」，在学习理论框架下说明 LLM 无法学会全部可计算函数，因而总会产生幻觉；现实世界更复杂，幻觉同样不可避免。<https://arxiv.org/html/2401.11817v1>
- **《Hallucination Mitigation in Large Language Models》**：幻觉被描述为「模型学习按上下文生成最可能的下一词，而不是对着真值核验断言」；缓解需要架构、训练、推理与应用层防护的组合，**没有单一技术能完全消除**。<https://dileepadev.github.io/learn-ai/generative-ai/hallucination-mitigation>
- **《Survey of Hallucination in Natural Language Generation》**（ACM Computing Surveys，DOI 10.1145/3571730）：较系统地综述幻觉的度量、缓解与任务特异问题。<https://doi.org/10.1145/3571730>

**本系统映射（D-107）**：不把「少说几句」当防幻觉；在我们的入口里，生成式语言模型不直接产出判定结论——结论由 TSRL 形式化槽位 + 确定性检查器/独立复算给出，语言层只做转述、释义与交接。这与上述文献的结论一致：**需要外部校验器**，而不是靠模型自觉。

### 1.2 验证链与形式化逐步证明能显著压缩幻觉

- **《Chain-of-Verification Reduces Hallucination in Large Language Models》**（ACL Findings 2024）：先规划核验问题、再逐项回答、最后修订草稿的 CoVe 流程可减少幻觉；直接生成整条验证链有时反而会复述已有幻觉。<https://aclanthology.org/2024.findings-acl.212.pdf>
- **Jha et al., Dehallucinating LLMs using Formal Verification**（2023）：用形式化验证发现不一致，并通过对话迭代提示直至收敛到形式验证器可接受的回答。<https://users.cs.fiu.edu/~sjha/papers/2023_ICAA_LLM_Dehallucinating_Jha.pdf>
- **使用 Lean 4 对 LLM 推理步骤逐步形式化核验的报道**：为数学断言逐阶段给出可检查的证明与审计轨迹，以可验证证据降低幻觉。<https://quantumzeitgeist.com/large-language-models-verified-with-formal-mathematics-reduce-hallucinations>

**本系统映射**：每条判定必须带「检查器 + 证据（已知边/占用窗/读法来源）+ 可选独立复算」，不能只给一句自然语言结论；N92 新增的拓扑可达性同样输出**路径见证**（A—B—C，共几段），而不是只回「能到」。

### 1.3 交通领域已有专门基准揭示：准确率不等于推理正确

- **TransportBench**（Usman et al., 2024，交通系统工程 LLM 基准）：覆盖规划、设计、管理、控制等主题，用人类专家评估商用/开源 LLM 的**准确性、一致性与推理行为**；摘要指出模型有时「结论正确但推理有缺陷」，并考察对题目做修改后的推理表现。<https://www.usmanahmedsyed.com/publication/usman-2024-transportbench/Usman-2024-TransportBench.pdf>
- **NAACL 2025 Industry Track：交通事件场景的跨语言幻觉基准**：基于维也纳 2013–2023 年近 99,869 条真实交通事件记录，评估 ≥9 个先进 LLM 在时空域分类中的稳定性/可追溯性；摘要强调在交通运输这类高风险领域，准确性、稳定性与可追溯性仍是核心顾虑。<https://aclanthology.org/2025.naacl-industry.4>
- **Traffic-MLLM**（arXiv:2509.11165）：指出通用多模态大模型因细粒度领域知识不足会出现类似「模型幻觉」的问题，采用检索增强（RAG）+ 思维链（CoT）与交通知识提示来改进因果推断。<https://arxiv.org/html/2509.11165v1>

**本系统映射**：TransportBench 的「结论对但推理错」正是我们要挡的——本系统把**规范句、条款/行号、读法来源、复算清单、证据键**全部写进答复；不接收「只给结论不给依据」。同时承认边界：本地系统不是万能交通 LLM，**能力外的问题明确转交/拒判，不硬答**。

### 1.4 用逻辑语言形式化交通规则已是成熟路线

- **Rizaldi & Althoff** 用高阶逻辑（HOL）形式化维也纳道路交通规则；后续工作扩展到 LTL 形式化德国交通规则（见下条文献引用）。
- **Esterle, Aravantinos & Knoll, “From Specifications to Behavior: Maneuver Verification in a Semantic State Space”**（IEEE IVS 2019，DOI 10.1109/IVS.2019.8814241）：用 LTL 描述超车、汇入等机动动作的状态序列，做语义状态空间中的机动验证。<https://doi.org/10.1109/IVS.2019.8814241>
- **《A Visual Logic for the Description of Highway Traffic Scenarios》**（DOI 10.1007/978-3-319-02812-5_17）：给出面向公路交通场景的逻辑描述与自动机语义，便于形式化分析。<https://doi.org/10.1007/978-3-319-02812-5_17>

**本系统映射**：我们沿用 TSRL 作为「交通语义表示」的受控逻辑层：自然语言先归一到槽位/规范句，再做确定性判定；N92 把拓扑从「直达边存在性」扩展到**在已给运行区段边集上的确定性可达性（无向 BFS + 路径见证）**，仍不引入任何未给事实或常识。

## 2. 本系统的多层面可验证架构（N92 视图）

| 层面 | 做什么 | 防幻觉机制 | 代表能力 |
|---|---|---|---|
| L0 TSRL 语义归一 | 自然语言 → 槽位/规范句 | 只归一不推理；模糊阈值/口径敏感不硬读 | `nlu/utterance.py`、`nlu/retry.py` |
| L1 确定性判定 | 容量 / 最小间隔 / 超速 / 拓扑 | 闭世界：只用手上事实；缺信息即拒判/追问 | `check/core.py` |
| L2 数值计算与复算 | 行程时间、速度、能力、重叠、单位换算 | 第二条路径独立复算，不复算不称 B 级 | `numeric/tasks.py` + `verify` |
| L3 TSRL 关系推理 | 直达边存在性 + 给定边集上的可达性路径 | BFS 只在清单内搜；路径见证；不猜清单外边 | N92 `_check_topology` |
| L4 标准与术语 | A 级原文（条款+行号）/ P 级项目定义 | 没有原文不造 A 级；表外词如实说未收录 | 72 条术语 |
| L5 元信息与边界 | 能力自述、数据来源、转交单 | 问系统自己如实答；能力外不硬答 | `modes/meta|capability|handoff.py` |
| L6 多轮承接 | 改阈值/改窗/补格/为什么 | 只做定点改写并回显规范句；不跨题型硬接 | `nlu/followup.py`、`serve/session.py` |

## 3. 对适用性的结论（基于本轮检索）

1. **不要走「训练一个通用交通 LLM 自由回答」的路**：文献一致表明幻觉无法根除，高风险交通场景需要外部校验与可追溯证据；
2. **把 LLM 放在它该在的位置**：做语言归一、释义改写、转交与解释，把「判定/计算/路径」交给确定性 TSRL 检查器，是既保适用性又保安全的路线；
3. **下一步的扩展优先级**：先补「有明确形式语义、可给证据/见证」的能力（如可达性、更多可复算量），再补「只能转交」的能力说明；术语只按可核对来源添加，不编 A 级。

## 4. 引用边界

以上 1.1–1.4 的事实描述均来自搜索返回的摘要片段；具体论文数据、实验设置与完整结论需以原文为准（本轮未逐篇下载全文）。本仓库的判定与测试数据不依赖这些网页内容，文献只作为设计依据。