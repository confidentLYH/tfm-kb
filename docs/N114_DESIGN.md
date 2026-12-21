# N114 设计说明（D-129）：底层资料库 + 分支小模型 + 自然语言↔TSRL 四段流程

## 背景与三项用户要求

1. **搜索框式首屏 + 分支小模型**：打开页面先是一个类似搜索引擎的提问框，下方列可点选的小模型（自动 / 判定 / 计算 / 术语·资料 / 元信息 / 双语）；选小模型后只跑该题型需要的阶段，节约时间但不降准确度，不成品自动回退完整管线。
2. **模型存储内容补齐底层资料**：至少含 TSRL 专著手册、T/ITS 0293.1–0293.5 五部团体标准、欧帆与王佳佳两篇硕士论文、科技报告（12.2 版）；回答时逐字摘录、给出来源与章节，不调用外部大模型、不生成。
3. **显式四段流程**：`自然语言 → TSRL 逻辑语言 / 规范表示 → 逻辑推理与核验 → 自然语言输出`；判定题展示真实编译出的 TSRL 事实，计算题展示公式与输入，术语/资料/元信息题如实标注「未进入判定编译」，不伪造逻辑式。

## 资料抽取（本地离线）

- **`tools/extract_materials.py`**：读取桌面团队资料目录中的 4 份 `.docx`（含初发出版社《交通语义表示语言：知识表达、交互与推理》）与 5 份标准 PDF（PDF 走 MinerU 转 Markdown，符合用户偏好），按章节/段落切块，跳过目录、图清单、参考文献、致谢、学位论文数据集等噪声段；产出：
  - `data/materials/chunks.jsonl`：1888 条原文片段，字段 `id/source/title/short/kind/section/seq/text/chars`；
  - `data/materials/sources.json`：9 份来源、总字符 623,477，含每份 `chunks/chars/sections/sha256_16`。
- 来源分布：初发出版社专著 547 条、0293.1 48 条、0293.2 89 条、0293.3 55 条、0293.4 72 条、0293.5 45 条、欧帆论文 242 条、王佳佳论文 230 条、科技报告 560 条。

## 资料检索与问答

- **`src/tfm/knowledge/materials.py`**：纯本地确定性检索（无外部模型）。支持中英文 n-gram、术语表别名扩展（仅长度 ≥3 的 alias）、来源过滤（专著/标准分册/论文/科技报告）、定义句式加权、标准「本文件规定」范围加权、正文强命中硬门（避免「匝道控制」靠「控制」凑分）、同章节去重。
- **`src/tfm/modes/material.py`**：显式点名「专著 / 标准 / 论文 / 报告」且非判定题时走原文摘录；`Answer(action="explain", mode="material", grade="A", route="material", verdict=None, codes=("material_hit",))`；正文只逐字引用 1–2 条命中并标 `《short》（kind） § section` 与片段 id；问「定义/含义」只保留最强 1 条，避免第二条同术语语法段落稀释重点；找不到返回 `None`，不拿弱相关段落硬凑。判定题特征（括号区间、容量/间隔/超速/拓扑/区段/列车等）由 `looks_formal` 挡住，不抢原判定管线。
- **`src/tfm/explain/answer.py`**：在能力/元信息/释义前加显式资料问句路由；释义 `no_term` 且元信息未命中后，在非判定时回落严格阈值资料检索。`llm/contract.py` 为 `mode=="material"` 增加 A 级原文摘录 caveat。

## 分支小模型（窄而准）

- **`src/tfm/modes/branches.py`**：闭集 `auto / judge / calc / info / meta / en`，每个分支带中文标签、短名、标签、说明与例句；`try_branch` 先做窄前置条件，再只调用对应阶段：
  - `judge`：只跑 `_answer_once`；仅当直接 `explain` 且非计算题才接受，澄清/拒答一律回退（简写窗、同义归一、跨轮补格都可能救回）；
  - `calc`：只跑数值层；仅接受 `mode=="compute"` 或 `route=="numeric"`；
  - `info`：显式资料 → 术语表 → 严格资料检索；
  - `meta`：只查能力自述/系统元信息/规则说明；
  - `en`：英文直接走双语兼容层。
- 任何分支遇到不归自己管的问法都回退完整 `_answer_full`，trace 如实记 `branch:selected=…`、`branch:used=auto/fallback`、`branch:fallback=原因`；`answer_with_model()` 统一包装，保证分支与完整管线共用同一确定性内核。
- 诚信边界优先于分支：明确要求编造/引用不存在依据的问句不进任何小分支。
- 默认 `model=None` 与旧行为逐字节一致；未知 model 归一到 `auto`，不报错不猜。

## 四段流程装配

- **`src/tfm/serve/pipeline.py`**：`build_pipeline(question, resp, requested_model, session, elapsed_ms)` 只装配同一份 `ask` 响应为四段 `stages`，不另跑推理：
  1. **自然语言**：用户原话；多轮时附会话承接/补格后的整句。
  2. **TSRL / 规范表示**：判定题展示 `to_tsrl` 编译结果，或从 `check.proof.bounds` 还原 `Occupancy(T1, Section_BC, 0, 8)` 等事实与约束；计算题展示公式与输入；资料题展示主题短语/检索词/来源过滤；术语题展示 `term/source`；元信息/转交/诚信边界标注 `nonformal`；澄清/拒答注明停点，绝不伪造 TSRL。
  3. **逻辑推理 / 核验**：动作、结论、模式、码、证明要点（峰值/余量/复算逐项/命中片段 id/待补槽位）与追迹。
  4. **自然语言输出**：答案正文原样。
- **`src/tfm/serve/http.py`**：GET 新增 `/api/materials?q=&top=`；新增 `/data/materials.json` 静态数据路由；POST `/api/ask` 在请求体带 `explain:true` 且成功时，在信封外层附加 `pipeline`（`response` 仍严格 15 字段；老请求不传 explain 保持原形状）；分支耗时由服务端实测写入 `pipeline.model.elapsed_ms`。

## 界面与导出

- **`tools/web_template.html`**：首屏改为搜索框式问答（`search-hero` + `askQ`/`askSend`），下方分支卡片（`askModelCards`）与示例芯片；回答下方展示四段流程卡片（`askPipeHtml`），分支直通/回退/耗时如实显示；新增「资料库」页签（`viewMaterials`/`matSearch`）：9 份来源卡片、片段统计、检索框与逐字摘录结果；本地接口不在时回退读取静态 `data/materials.json` 做同样关键词检索。
- **`tools/export_web.py`**：全文只导出到 `web/data/materials.json`（1888 条，约 2.0MB），`web/index.html` 仅内联精简 `materials_meta`（来源数/片段数/总字数/来源列表），单页保持约 约317KB，双击即可离线浏览；manifest 同时登记 `materials_meta` 与 `materials_full`。

## 测试与自检

- 新增 **`tests/test_n114.py`** 18 项：资料库产物完整性、5 类来源（专著/标准/科技报告/两篇硕士论文）原文摘录、定义题只留最强 1 条、判定/离题不被劫持、judge/calc/info/meta/en 分支命中、错误分支回退且与完整管线一致、未知 model 归 auto、handler 15 字段契约不变、四段流程 TSRL 事实/公式/检索词/非正式标注、模板与导出页静态断言、导出单页体积护栏。
- 为守住 `test_architecture.py`「单文件 ≤800 行」护栏，将分支包装迁入 `branches.py` `answer_with_model()` 并精简 `answer.py` 冗长注释至 ≤800 行。
- 真实本机 HTTP 复核（8765）：`/api/ask` 带 `model`/`explain`、`/api/materials`、`/api/health` 均通过；内置浏览器真实页面验证：选择「判定小模型」→ 提问容量题 → 页面展示 `模型 判定小模型 直通` 与四段流程（第 2 段显示 `Occupancy(T1, Section_BC, 0, 8)`、`Occupancy(T2, Section_BC, 6, 10)`）；资料库页签展示 9 来源/1888 片段/623k 字，检索「科技报告的创新点是什么」命中 2 条并显示章节与片段号。

## 如实保留的边界

- 资料检索是关键词匹配 + 逐字摘录，不是语义理解或全文阅读；未命中或弱相关会明说没有，并提示核对原文对应章节；来源片段含学位论文/科技报告全文，公开导出前请注意仓库可见性（用户此前要求整合并放 GitHub）。
- 「分支小模型」是任务专用确定性分支，不是神经网络权重压缩；节省的是无关检查阶段，实际耗时以服务端 `elapsed_ms` 为准。
- 四段流程是展示层装配，与答案同源；不对非判定题伪造 TSRL 逻辑式。
- 论文与报告全文由 MinerU / python-docx 抽取，公式/图表题注可能有识别噪声；引用以原文为准。
- 本轮仍只做本地提交时若远端不可达，push 另说明。