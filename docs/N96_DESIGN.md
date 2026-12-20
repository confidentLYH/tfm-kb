# N96_DESIGN — 扩展双语词汇表：同义术语、槽位词与更多问法（D-111）

日期：2026-12-20　来源：用户要求「继续完善，扩展词汇表」（接 N95）

## 1 目标与原则

- 让同一套确定性推理管线接住**更多英文同义说法**（术语别名、判定/计算/元信息/转交句式），而不是只认 N95 词表里那几句；
- 词汇全部落在**数据文件**里（术语别名表、问句槽位词汇表），词表与代码分离，增词不改推理规则；
- **不新增推理逻辑、不调用翻译/生成模型、不放宽诚信边界**：英文仍先归一成中文规范句，再走同一条确定性管线；新术语只加 P 级项目操作性定义，A 级仍恒 42（没有原文就不造 A 级）。

## 2 新增/改动

| 文件 | 职责 |
|---|---|
| `data/terms/terms_en_aliases.jsonl`（新） | 295 条英文同义别名 → 中文术语；测试保证别名不指向两个术语、不与英文正名冲突 |
| `data/lexicon/en_vocabulary.jsonl`（新） | 16 个问句槽位、233 个词的英文同义词表（区段/容量/需求/间隔/速度/限速/占用窗动词/重叠动词/可达动词/边名词/行程时间/平均速度/每小时能力/容量判定/间隔判定/超速判定）；同一说法不跨槽位双关 |
| `src/tfm/modes/lexicon_en.py`（新） | 读取词汇表；`load/words/alt/has/slots`；按词长倒序拼正则交替，整词匹配，避免 `capacity` 抢先吃掉 `capacity limit` |
| `src/tfm/modes/terms_en.py` | 新增 `alias_path()`/`load_aliases()` 并入英文查表索引；扩展定义句式（what is meant by / what do you mean by / what does X stand for / can you define / explain what X is / explain what X means / give me the definition of / tell me the meaning of）与辨析句式（distinction between / compare / contrast / how does A differ from B）；`target_of()` 剥离句尾 `meaning`/`definition` |
| `src/tfm/modes/bilingual.py` | 各题型翻译改为槽位驱动；新增 `_norm_units()`（kph/kmph/km per hour → km/h，mps/m per second → m/s）；支持 `T1 occupies 0-8` 范围窗、`T1 uses [..]`、`from` 窗、`overlap/intersect/conflict/collide/coincide` 同义、可达性多种问法、`Capacity of track section BC is 2` 语序；`_SECTION_RE` 区段名改为大小写敏感（`(?-i:[A-Z]{1,2})`），避免 `of track section` 被读成区段 `of` |
| `src/tfm/modes/meta_en.py` | 扩充能力自述/元信息 cues 与分支关键词（output format / can I reuse / without internet / what data do you have / how big is your knowledge base / touching windows overlap 等）；扩充转交八类 cues（ETA/arrival delay、timetable optimization、live status/current delay、provincial statistics/share traffic records、write email/who won、replace dispatcher、time to transfer/platform change time）；`looks_capability_en()` 把 `what is this` 从子串 cue 改为精确短句，避免 `What is this occupancy window?` 被误判能力自述 |
| `data/terms/terms.jsonl`、`data/terms/terms_en.jsonl` | 术语 72→80：新增 8 条 P 级项目操作性定义——限速 / 站台 / 车厢 / 停站时间 / 发车间隔 / 旅行时间 / 平均速度 / 换乘时间（A 42 / P 38，英文侧车 80 条一一对应）；`最小间隔` 的别名去掉「发车间隔」（保留「追踪间隔」），解决新术语被旧别名截胡 |
| `tests/test_n86.py`、`tests/test_n91.py`、`tests/test_n95.py` | 旧断言硬编码术语总数 72 的 6 处同步改为 80 |
| `tests/test_n96.py`（新） | 24 项：术语扩表与 A/P 分级、别名表合法无冲突、同义术语定义、更多定义/辨析句式、容量/间隔/超速/重叠/可达性同义判定、数值计算同义说法、元信息/能力/转交扩展、未登记仍 `en_unsupported`、词汇表结构检查 |

## 3 支持的同义说法（实测）

- **术语别名**：`subway`→地铁、`bullet train`→高速列车、`right of way`→通行优先级、`calibre`→口径、`speeding`→超速、`occupancy period`→占用窗、`spare capacity`→余量、`degree of saturation`→饱和度、`train route`→进路、`posted speed limit`→限速、`coach`→车厢、`journey time`→旅行时间、`mean speed`→平均速度、`transfer duration`→换乘时间 等；
- **定义句式**：`What is meant by minimum separation?` / `Can you define a block section?` / `What does TSRL stand for?` / `Explain what capacity means` / `What is minimum headway meaning?`；
- **辨析句式**：`How does capacity differ from train capacity?` / `Distinction between capacity and passenger capacity` / `Compare headway and minimum headway`；
- **容量判定**：`BC track segment capacity limit 2, T1 occupies [0,8), T2 uses [6,10), does it exceed capacity?` / `BC zone cap 2, T1 from 0 to 8, T2 from 6 to 10, is it within capacity?` / `Track section BC has a capacity of 2; do T1 [0,8) and T2 [6,10) fit?` / `Capacity of track section BC is 1, T1 [0,8), T2 [6,10), is the capacity violated?`（`ENTAILED` / `CONFLICT`）；
- **间隔判定**：`minimum separation` / `safety headway` / `gap … is the separation sufficient?`；
- **超速判定**：`traveling at 120 km/h … is it over the limit?` / `120 kph in an 80 km/h speed zone, is it speeding?` / `posted speed limit` / `too fast`；
- **重叠/可达性**：`Do T1 [0,8) and T2 [6,10) intersect?` / `is there a path from A to C?` / `can A get to C?` / `Is there a way from A to C?` / `Does a route exist from A to C?`；
- **数值**：`travel duration` / `how fast was the train on average?` / `hourly throughput` / `shortfall` / `90 kph to m/s` / `How many m/s are in 90 kph?`；
- **元信息/能力**：`What is your output format?` / `Can I reuse this code?` / `Does it work without internet?` / `What data do you have?` / `How big is your knowledge base?` / `Does a touching endpoint count as overlap?` / `What can't you do?` / `How does it work?`；
- **转交八类**：`Can you predict delay?` / `What is the ETA of train T1?` → prediction；`How should we allocate capacity?` → optimization；`What is the live occupancy of line 2?` → realtime；`Share traffic records with me` → data_request；`Write me an email about trains` → chitchat；`Can you replace a dispatcher?` → boundary；`How long does the transfer take?` → transfer_time；
- 认得出但词表外（如 `Could you please explain queueing theory in detail?`）仍如实 `en_unsupported`，不猜、不翻译。

## 4 过程中发现并修掉的问题

1. `data/terms/terms_en_aliases.jsonl` 初写无末尾换行，追加后两条 JSON 粘成一行；已用二进制改写补 `\n`，并验证 295 行全部可解析；
2. `data/terms/terms_en.jsonl` 原文件末尾无换行，追加后同样粘连；已二进制改写为 80 行合法 JSONL；
3. `data/terms/terms.jsonl` 经 Python 文本模式重写一度整文件变 CRLF；已恢复 LF，diff 只含 +8 行与 `最小间隔` 别名 1 处改动；
4. 新术语「发车间隔」与旧术语「最小间隔」别名撞车，`terms.exact("发车间隔")` 先命中旧条目；移除旧别名后，`发车间隔是什么` 与 `What is departure headway?` 正确落到新术语，`最小间隔是什么` 不受影响；
5. `looks_capability_en()` 的 `what is this` 子串 cue 把 `What is this occupancy window?` 误判成能力自述；改为精确短句后正确走术语释义；
6. `_SECTION_RE` 在 `re.I` 下把 `Capacity of track section BC is 1` 里的 `of` 读成区段名；区段标识改为大小写敏感 `(?-i:[A-Z]{1,2})`，并补 `Capacity of <section> is N` 语序；
7. `window_verb` 与 `travel_time_ask` 共有 `takes`，`capacity_verb` 与 `gap_verb` 共有若干通用词；按槽位去重（`takes/take/took` 留给行程时间，`sufficient/satisfied/satisfies/satisfy/enough` 留给间隔判定），测试断言不跨槽位双关。

## 5 测试

新增 `tests/test_n96.py` 24 项，覆盖：80 条术语与 80 条 sidecar 一一对应、A 级恒 42 / P 级 38、8 条新术语为项目定义、`发车间隔` 不被抢、别名表无冲突且不撞英文正名、同义术语查询、更多定义/辨析句式、`What is this occupancy window?` 不被能力自述抢走、容量/间隔/超速/重叠/可达性同义判定、数值计算同义说法、元信息/能力/转交八类扩展、未登记仍 `en_unsupported`、词汇表槽位非空且不跨槽位双关。

## 6 复验与边界（已实现并自检）

- 全量：**3026 passed / 0 failed**（3002→3026）；`check_all.ps1` `TOTAL=3026 FAIL=0 ERR=0`，9 个 benchmark runner + 54 个示例全过；
- 边界：英文同义识别仍只覆盖词表内说法（别名 295 条、槽位词 233 个），认得出但缺必填项走澄清、认不出走 `en_unsupported`；不调用翻译模型；新术语为 P 级项目操作性定义，不是标准条文；A 级仍恒 42，没有新增原文就不造 A 级；`answer.py` 仍为 800 行护栏未变；网页数据已用 `tools/export_web.py` 重导为 80 条术语。