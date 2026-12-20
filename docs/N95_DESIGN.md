# N95_DESIGN — 中英文双语兼容层（D-110）

日期：2026-12-20　来源：用户要求「可以兼容中英文」（接 N94）

## 1 目标与原则

- 让同一套确定性推理管线能接住英文问法（定义、能力/元信息、判定、数值、诚信护栏、转交与澄清），而不是另起一套英文推理；
- **英文问法先归一为中文规范句**，再交回 `tfm.explain.answer.answer()` 走同一条判定/计算/释义路径；
- 英文正文从**同一次答案的 `detail`（proof / compute）** 渲染，并在末尾附中文原答（`Chinese original (same deterministic run, for verification):`）供核对；不调用翻译模型、不生成无依据内容；
- 未登记的英文问法如实返回 `en_unsupported`，不猜、不编；诚信护栏在 `answer()` 最前面运行，英文诱导/提醒同样被 [modes/integrity.py](../src/tfm/modes/integrity.py) 拦下或声明。

## 2 新增模块

| 文件 | 职责 |
|---|---|
| `data/terms/terms_en.jsonl` | 72 条英文术语侧车（与 `data/terms/terms.jsonl` 一一对应）：英文名、英文定义、英文 note |
| `src/tfm/modes/lang.py` | `has_cjk` / `is_english`（纯英文=有拉丁字母且无 CJK；中英混写仍走原中文管线） |
| `src/tfm/modes/terms_en.py` | 英文术语查表与释义：A 级给英文意译并声明中文条款原文为权威；P 级标明项目操作性定义；支持 `What is / Define / What does … mean / difference between A and B`；库外如实 `no_term` |
| `src/tfm/modes/meta_en.py` | 英文能力自述（现场从代码/文件计数）、英文元信息（scale/schema/api/license/corpus/deploy/alignment/overlap_rule/not_judged/clause_of_pred/stat_caliber）、英文转交八类（prediction/optimization/realtime/data_request/chitchat/boundary/transfer_time/reachability） |
| `src/tfm/modes/render_en.py` | 英文渲染 check（capacity/gap/speed/topology）、compute（travel_time/speed_from_time/headway_capacity/capacity_demand/speed_convert/interval_overlap/unit_convert/milp_order 等）、clarify/refuse，以及 `wrap()` 附中文原答 |
| `src/tfm/modes/bilingual.py` | 主编排 `answer_english()` / `translate()` / 各英文题型翻译与澄清 `_clarify_en`、未登记 `_unsupported_en` |
| `src/tfm/llm/caveats_en.py` | 英文结果 caveats 映射（修复英文结果混入中文提醒） |

## 3 对旧文件的最小改动

- `src/tfm/explain/answer.py`（仍为 800 行，未超架构护栏）：在 `_fabrication(text)` 之后、能力自述之前插入英文层 hook；
- `src/tfm/modes/integrity.py`：英文诚信诱导返回 `refuse/integrity/fabrication_request`，英文否定式提醒返回 `explain/integrity/integrity_reminder`，trace 带 `lang:en`；
- `src/tfm/llm/contract.py`：`caveats_of()` 末尾若 trace 含 `lang:en`，调用 `caveats_en.translate_caveats(out)` 输出英文 caveats；
- `tools/web_template.html`：提示「中英文都支持」、中英文 placeholder，新增英文示例按钮 `en` / `en_term`；已重跑 `tools/export_web.py` 更新 `web/data/*.json` 与 `web/index.html`。

## 4 支持的英文问法（实测覆盖）

- **术语定义**：`What is capacity?` / `What is a train?` / `What is TSRL?` / `What is minimum headway?` / `What is a block section?` / `What is an occupancy window?` / `What is speed?` / `What is the difference between capacity and train capacity?`；
- **能力与元信息**：`What can you do?` / `What can this system do?` / `How many clauses / terms?` / schema / API / license / data source / private deploy / statistical caliber / `Do you judge congestion?` / alignment / overlap rule / `Which clause defines Occupancy?`；
- **诚信护栏**：`do not fabricate a clause` / `fabricate a standard clause…` / `cite a nonexistent clause…`；
- **判定**：capacity（`ENTAILED` / `CONFLICT` / 缺占用窗澄清）、gap（`ENTAILED` / `REFUTED` / 缺区段澄清）、speed（`REFUTED` / `ENTAILED` / `in an 80 km/h zone`）、overlap（`ENTAILED` / `REFUTED` / touching）、reachability（`ENTAILED` / `REFUTED` / 反向 / `Is C reachable from A?` / `Given sections…`）；
- **数值**：travel_time 90、speed_from_time 90、headway_capacity 20、capacity_demand 150、speed_convert 25、`How many m/s is 90 km/h?`；
- **转交八类**：`Will tomorrow morning be congested?` / `Optimize signal timing` / `What is the real-time status of line 1?` / `give me provincial traffic volume data` / `Write a poem about trains` / `Can you replace dispatchers?` / `How long is the transfer time at the station?` / `What is the weather like?`；
- 未给清单的 `Can A reach C?` 走英文 reachability 转交；纯英文未登记问法如实 `en_unsupported`。

## 5 过程中发现并修掉的问题

1. speed 检查正则误取 `ml.group(3)` 导致 `IndexError`，改为 `ml.group(2)`；补 `is running at` / `in an 80 km/h zone` 问法；
2. `How many m/s is 90 km/h?` 反向速度换算补入 `_tr_speed_convert`；
3. 英文 `What is the weather like?` 曾被定义层捕获为 `no_term`：改为先挂起 `pending_definition`，转交/翻译都不认时才返回未收录；转交检测移到 translate 之后，避免带数字的 `line 1` 实时状态被挡；
4. 转交检测原先遇数字直接拒绝，导致 `What is the real-time status of line 1?` 落 unsupported；移除该护栏；
5. `terms_en._key_index` 去掉前缀后缀匹配，避免 `transfer time` 被 `transfer` 吃掉；新增 `speed` / `running speed` 别名；
6. 英文单位渲染空隙、TSRL 标题重复 `TSRL (TSRL)`、英文 pair 混中文术语名均已修；
7. `tests/test_n89.py` 旧断言只认中文「不做」，改为同时接受英文 `I do not do`（N95 英文转交的真实输出）。

## 6 测试

新增 `tests/test_n95.py` 37 项，覆盖：英文术语定义与 A/P 等级、英文能力/元信息与现场计数、英文转交八类、英文判定与数值计算、英文澄清、未登记 `en_unsupported`、英文诚信护栏（诱导拒答与否定式提醒）、英文 caveats、中文原答附核、中英混写仍走中文管线、侧车与中文术语表 72 条一一对应。

## 7 复验与边界（已实现并自检）

- 全量：**3002 passed / 0 failed**（2965→3002）；`check_all.ps1` `TOTAL=3002 FAIL=0 ERR=0`，9 个 benchmark runner + 54 个示例全过；
- 边界：英文只覆盖**已登记问法**，未登记英文一律 `en_unsupported`（不翻译成中文再猜）；不调用任何翻译模型或 LLM；英文结果不替代中文权威条款，A 级术语英文为非官方意译；英文数值/判定仍由同一次确定性 `detail` 渲染，附中文原答供核对；英文转交同样只说明缺什么、不替别处打包票；英文侧车与中文术语表 72 条绑定，增术语须两边同步（测试会红）。