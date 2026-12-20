# N104（D-119）第 10 轮 90 人 + 20 项误操作试用与三处第一体验收口

## 背景

用户要求模拟不同需求用户（10 专业课教师 / 20 相关专业学生 / 20 不相关专业人士 / 10 企业级人士 / 30 其他角色）在真实本机网页上使用，并模拟误操作检查纠正机制。N103 后第 9 轮遗留的 S17、L12 已修，本轮用同一套 90 人画像（3 问/人 = 270 轮）+ 20 项误操作（原 15 项 + 新增 5 项跨题型/国标/空会话/等待提示）在 N103 服务上逐轮点真实页面控件复测，并在发现三处第一体验缺口后当场修复。

## 改动

### 1. 真实网页试用与误操作

- `outputs/trial10_collector.py`（本机采集器 127.0.0.1:8766，`/plan`、`/save`、`/save_misop`）、`outputs/trial_round10_plan.json`（90 人，与第 9 轮同画像）、`outputs/analyze_trial10.py`（生成 `outputs/trial10_matrix.md`）；均为本地复现脚本，不入库。
- 90 人 × 3 问全部通过内置浏览器打开 `http://127.0.0.1:8765/`「问一句」页签，真实点「新会话」、输入、点「发送」、读 DOM 回答与 meta；270 轮全部 `kind=answer`，`explain 210 / clarify 19 / refuse 41`，`signature 0/270`（第 9 轮 35/270）。
- 误操作 M01–M20 在真实页面控件上执行并记录：M01–M15 沿用第 9 轮并复测；M16 容量→最小间隔→容量三步跨题型承接；M17 英文可达性后中文跨题型短句不吞下一句；M18 国标最小间隔 2 分钟问法；M19 空会话首句跨题型短句不设等待态；M20 发送中点击 `#askSendWait` 提示。20 项全部通过，详见 `docs/TRIAL_ROUND10_USERS.md` §3。
- 试用后处理：`outputs/trial_round10_misops_raw.jsonl` 仅保留 M01–M20；网页复核记录单独存 `outputs/trial_round10_recheck.json`。

### 2. 三处第一体验缺口修复

- `src/tfm/modes/capability.py`：`CUES` 增补整句式「这个系统是什么 / 这系统是什么 / 系统是什么 / 这个系统是啥 / 这系统是啥 / 介绍一下这个系统 / 这个系统介绍 / 这个系统介绍一下 / 这是什么系统」。O16 不再被释义拿去说「本库没有收录『这个系统』」，走高优先级能力自述（仍是数字护栏，带数字不进）。
- `src/tfm/modes/define.py`：术语查不到且目标为纯 ASCII 时，延迟导入 `terms_en.lookup(target)` 查英文侧车/别名表；命中则用同一中文术语与 `_render` 渲染，开头说明「「X」在英文侧车对应术语「Y」」，trace 带 `via:term_en`；未登记词（如 `foo bar 是什么`）仍 `no_term`，不改既有英文整句入口与 A/P 级来源。
- `src/tfm/modes/meta.py`：`CUES` 增补引用线索；新增 `_answer_citation(c)` 与 `citation` 分支，只给可核对最小写法（《自主式交通系统 交通语义表示语言 第1部分：通用定义》T/ITS 0293.1—2025 第 6.1 条、P 级标「本系统操作性定义（非标准条文）」、当前本地 53 条铁路条款、不提供期刊/GB/T 7714 样式、不替未收录部分补引用），不抢 `引用不存在的标准` 的诚信拦截。
- `src/tfm/modes/meta_en.py`：新增 `_citation_en()`、_META_CUES 引用触发词与 `citation` 分支，与中文同源（条款数仍现场取 `meta._standards()`）。

## 测试与复核

- 新增 `tests/test_n104.py` 9 项：三组（自述 2 / 中英混写术语 4 / 引用格式中英文 3），含未登记英文词仍 `no_term`、英文整句与中文纯术语不回归、引用格式不抢 integrity 与 standard_docs/usage。
- 全量 **3259 passed / 0 failed**（3250→3259）；`check_all.ps1` 全绿；8765 已重启加载 N104 代码。
- 真实网页复核（重启 8765 后）：`这个系统是什么` → `explain/capability`；`occupancy window 是什么` → `explain/definition/P` 且正文「「occupancy window」在英文侧车对应术语「占用窗」」；`引用格式是什么` / `citation format` → `explain/meta`。
- 第 10 轮原始试用与误操作记录在 `outputs/trial_round10_raw.jsonl`、`outputs/trial_round10_misops_raw.jsonl`、`outputs/trial_round10_recheck.json`，报告 `docs/TRIAL_ROUND10_USERS.md`。

## 遗留（如实）

1. `红绿灯是什么` 等术语库外生活词仍 `no_term`（如实说未收录，不编定义）；要补需可核对来源。
2. `超速怎么判` 仍走判定管线回「速度或限速缺失…」，没有先讲四类规则；可下一轮加规则说明出口，但不能改变缺值不判。
3. 单位不明的改阈值（T05/S18）仍会 `unit_ambiguous` 追问单位，这是有意不猜。
4. 90 人是画像脚本复用第 9 轮问题集，不是新增画像或真人实验；N104 三处修复只做受影响三问的网页复核，未重跑 270 轮主流程。
5. M04/M05 并发场景用同步任务触发（本地接口太快），未用网络限速；服务端仍不做请求取消/队列。
6. GitHub 远端 DNS 仍不可达，未 push。