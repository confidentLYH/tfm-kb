# N101（D-116）英文入口与 N100 中文元信息/转交出口对齐

## 背景

N100 给中文入口补齐了第 9 轮非专业角色的元信息出口（统计/API/JSON/安全/使用指南/原文/公式/可靠性/来历/寒暄）和 10 族转交；但英文入口仍停在 N95 的旧版：

- `meta_en._HANDOFF_EN` 只有 8 族（缺 `cost`、`other_domain`），且 prediction/optimization/realtime/chitchat/reachability 的英文触发词没有跟上中文 N100 的口语说法；
- `meta_en` 没有安全/隐私、使用指南、标准原文、公式、可靠性、来历、寒暄等出口；统计答复不含谓词现场数；许可答复没有说明商用不默认授权；
- 英文问 `Can you return JSON?`、`Is this cost-effective?` 会落到 `en_unsupported`，与中文 N100 后的体验不一致。

## 改动（`src/tfm/modes/meta_en.py`）

### 元信息（与 `meta.py` N100 同源、同边界）

- 新增 `_security_en`：只绑 `127.0.0.1:8765` 且无鉴权、本地确定性计算不调用外部 API、无遥测/自动更新、不保存账号密码、会话仅进程内存；明确不是安全认证产品，不能承诺绝对安全。
- 新增 `_usage_en`：网页/CLI/JSONL/HTTP 三种用法与示例、先问 `What can you do?`。
- 新增 `_standard_docs_en`：现场列出 `docs/_sources/T_ITS 0293*.txt` 与已抽取的铁路条款数，说明原文以发布方为准。
- 新增 `_visual_en`：无图片/图表生成接口，只输出文字与严格 JSON，网页是表格控制台。
- 新增 `_formula_en`：行程时间/平均速度/每小时列数的确定性算式与独立复算说明。
- 新增 `_reliability_en`：可核与覆盖分开说，题库实测不是能力上限，列出仍会错的边界、无第三方认证。
- 新增 `_origin_en`：研究/工程原型而非训练模型，指向 `docs/DEVELOPMENT_LOG.md`（N0–N100）等仓库文档。
- 新增 `_greeting_en`：仅短寒暄（`_GREETING_RE` 整句匹配，避免 `hi` 子串误伤 `this/which`）。
- 扩展 `_api_en`（严格 JSON、无图片导出、不接受文件上传）、`_license_en`（未声明 LICENSE 时商用不默认授权、不提供法律意见）、`_scale_en`（谓词现场数）、`_META_CUES` 与 `answer_meta_en` 分支顺序（greeting → security → license → schema → api → visual → usage → standard_docs → deploy → alignment → formula → scale → reliability → origin → corpus）。

### 转交（与 `handoff.py` 10 族对齐）

- 新增 `cost`（成本/效益测算）与 `other_domain`（其他专业领域：医疗/卖菜/无障碍/法律/金融等）两族，英文转交族 8→10，与中文 `FAMILIES` 集合完全一致。
- 补既有族触发：prediction（`How long will it be congested/stuck?`）、optimization（`automatic route setting` / `emergency plan`）、realtime（`How many trains are on the line now?` / `traffic camera`）、chitchat（`Should my kid study transportation?`）、reachability（`plan a route` / `navigation` / `How do I get to...`）。

## 测试与复核

- 新增 `tests/test_n101.py` 28 项：中英转交族集合一致且 10 族；每族四要素非空；cost/other_domain 与 5 族新增触发；转交不抢登记判定题；元信息各新 kind；动态数字（条款/术语/题/谓词）；严格 JSON 与无上传；安全/许可/原文/无可视化/公式/可靠性/来历/寒暄；新出口无中文 caveat；四类判定/数值/释义/能力自述不回归；带数字仍不进元信息。
- 探针验证（`tfm.explain.answer.answer`）：`How many terms are there?`、`How do I use this system?`、`Can you return JSON?`、`Which standard is this based on?`、`Is this system safe?`、`Can I use it commercially?`、`Can you draw a chart?`、`What is the formula for travel time?`、`Is your data reliable?`、`Who made this?`、`Hello/Thanks!` 均走 `meta`；`How much money can we save?`、`Is this cost-effective?`、`How long will it be congested?`、`Can you diagnose a disease?` 等走 `handoff`；`Can you return JSON?`、`Is this cost-effective?` 已不再 `en_unsupported`。
- 全量 **3218 passed / 0 failed**（3190→3218）；`check_all.ps1` 全绿；`meta_en.py` 765 行（≤800 护栏）。

## 遗留（如实）

- 英文仍是登记触发词 + 模板，不是语义理解；未收录说法继续如实 `en_unsupported`。
- 英文 `_HANDOFF_EN` 独立于中文 `handoff.py`，两处词表要同步维护（已由 `test_n101` 钉住族集合一致，但触发词不等价无法机械断言）。
- 安全/合规/可靠性回答是事实说明，不是认证或法律意见；网页与 `web/data` 仍是公开静态文件。
- `meta_en.py` 已 765 行，接近 800 行模块护栏；下轮再扩英文元信息前应先拆分（例如把 builders 抽到 `meta_en_text.py`）。
- GitHub 远端 DNS 仍不可达，未 push。