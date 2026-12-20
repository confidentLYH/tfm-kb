# 第 13 轮多角色模拟试用报告（90 人 ×3 问 + 41 项误操作）

- 日期：2026-12-20
- 入口：内置浏览器真实打开 `http://127.0.0.1:8765/`「问一句」页签，逐人「新会话」后逐轮输入、点击发送、读取回复气泡与诊断条；**不是直接调 `/api/ask`**。
- 计划：`outputs/trial13_plan.py` → `outputs/trial_round13_plan.json`；采集器 `outputs/trial13_collector.py`（8767，启动时 `RESET=1` 清空）；分析 `outputs/analyze_trial13.py` → `outputs/trial13_matrix.md`。
- 原始记录：`outputs/trial_round13_raw.jsonl`（270 行）、`outputs/trial_round13_misops_raw.jsonl`（41 行）；修复前存档 `*_pre_fix.jsonl`（首轮 8 类缺口）、`*_pre_fix2.jsonl`（仅剩澄清码/反序恢复两处）。

## 一、人员构成

| 角色 | 人数 | 轮次 | explain | clarify | refuse |
|---|---:|---:|---:|---:|---:|
| 专业课教师 | 10 | 30 | 28 | 1 | 1 |
| 相关专业学生 | 20 | 60 | 49 | 10 | 1 |
| 不相关专业人士 | 20 | 60 | 46 | 0 | 14 |
| 企业级人士 | 10 | 30 | 30 | 0 | 0 |
| 其他角色（公务员、信号工、公交驾驶员、主持人、货代、翻译、数据工程师、无障碍倡导者、应急人员、图书馆员、专利代理人、标准化工程师、数据分析师、退休铁路职工、高中生、新生、交警、外国学者、家长、铁路爱好者、记者、创业者、律师、医生、快递员、农户、游客、历史学者、会计、产品经理） | 30 | 90 | 69 | 0 | 21 |
| **合计** | **90** | **270** | **222** | **11** | **37** |

问题集相对第 12 轮全部换新：教师侧重「泛指区段改写、带数字规则问法、公式→计算→改参数、中英概念关系」；相关学生侧重「多轮缺格→乱答→补对、取消重问、英文换算、跨题型」；无关人士侧重「术语/能力/转交/诚信拦截」；企业侧重「英文判定与计算、规则、合规、接口」；其他角色覆盖交通外围职业与开放问题。

## 二、最终结果（修复后）

- 270 轮：`explain 222 / clarify 11 / refuse 37`；**signature 0/270**，错误气泡 0，无动作标记 0。
- 结论分布：`ENTAILED 47 / REFUTED 23 / CONFLICT 4 / NOT_APPLICABLE 41 / — 155`。
- 模式分布：`meta 95 / definition 43 / handoff 32 / compute 32 / capability 10 / bilingual 5 / integrity 4 / followup 1 / — 48`。
- 组合分布：`explain/REFUTED/— 16`、`explain/ENTAILED/— 22`、`explain/—/meta 95`、`explain/ENTAILED/compute 25`、`explain/REFUTED/compute 7`、`explain/CONFLICT/— 4`、`explain/—/definition 42`、`explain/—/capability 10`、`explain/—/integrity 1`、`clarify/—/followup 1`、`clarify/NOT_APPLICABLE/— 5`、`clarify/NOT_APPLICABLE/bilingual 4`、`clarify/—/— 1`、`refuse/NOT_APPLICABLE/handoff 32`、`refuse/—/bilingual 1`、`refuse/—/definition 1`、`refuse/—/integrity 3`。

修复前 `outputs/trial_round13_raw_pre_fix.jsonl`：`explain 213 / clarify 19 / refuse 38`，`signature 2/270`。本轮把 19 次澄清中的 8 次真实缺口修成了直接回答/正确承接（详见 N111）。

## 三、本轮发现并修复的问题（N111）

| 编号 | 用户场景 | 修复前 | 修复后 |
|---|---|---|---|
| 1 | T03 泛指容量后 `加 T3 占用 [8,12) 呢` | 漏成澄清 | `explain/ENTAILED`，规范句保留 `X 区段` 并追加 T3 |
| 2 | T06 `T1 计划 0 进入占用 3，T2 计划 2 进入占用 2，最小间隔 1，最小总延误是多少` | 无法确定缺哪项 | `explain/ENTAILED/compute`，数值 2 |
| 3 | T06 追问 `T2 占用改成 3 呢` | 漏成缺窗澄清 | `clarify/followup` 明说暂不支持只改一个数、请完整重写 |
| 4 | S06 重叠追问 `T2 占用改成 [8,12) 呢` | 说「没有叫 T2 的占用窗」 | `explain/REFUTED/compute`，正确换成 `[8,12)` |
| 5 | S15 `DE 区段，T1 占用 [0,5)，T2 占用 [4,7)，超容量吗` | 误报缺占用起始时刻 | 只问「DE 区段的容量上限」，乱答被没收后 `容量是 1` 判 `CONFLICT`（超员 1 列） |
| 6 | S18 `速度是 85 km/h，限速 70 km/h 呢` 后 `为什么` | 未记住车次、为什么说没有上一问 | 承接改成 `T3 跑 85 km/h`，`为什么` 复述上一问 |
| 7 | T08 平均速度计算后 `Convert 36 km/h to m/s` | 当追问拒收 | `explain/ENTAILED/compute`，`36 km/h = 10 m/s`，复算 2/2 |
| 8 | O06 `capacity 是 Occupancy 吗` | 误入容量判定澄清 | `explain/definition`，说清「容量」是术语、`Occupancy` 是谓词（元数 4，标准 absent 台账可查） |
| 9 | L14 `早上好` | 未识别 signature | `explain/meta` 问候并给可照抄示例 |
| 10 | S09 `DE section minimum separation 3 minutes, is it satisfied?` | 澄清写「该区段」丢掉 DE | 澄清写「DE 区段」 |
| 11 | S15 澄清诊断码 | 沿用 `signature`，被统计成未读懂 | 改为 `missing`（正常澄清） |
| 12 | M35 反序窗被拒后再改对 | 上一问被拒答覆盖、改对也接不上 | 保留上一问，改对 `[8,12)` 正常重算 `REFUTED` |
| 13 | M36 `加 T3 呢` 漏写窗 | 直接「没读准」 | 明确追问哪列车、几点到几点，补 `T3 占用 [2,3)` 后 `ENTAILED` |

## 四、41 项误操作与纠正机制（真实网页）

第 12 轮 31 项全部回归通过：空提交/纯空格提交只给提示不产生气泡；连点只发一条；发送中再点提示「上一条还在发送中，你输入的内容已保留」；发送中切新会话不串台；70KB 超长被 `too_large` 拒绝后下一次正常；等待补格时整句新题能切走；等待态取消与乱答没收；跨题型改写不吞下一句；英文澄清连拒两次后重问恢复；规则问法→具体判定→为什么链路正常。

本轮新增 10 项：

| id | 场景 | 结果 |
|---|---|---|
| M32 | 缺容量后乱答「大概三列吧」再补「容量是 1」 | 第一轮 `clarify/NOT_APPLICABLE`（码 `missing`，待补 capacity）；乱答被明确没收并保留等待态；补对后 `explain/CONFLICT`（峰值 2 > 容量 1，超员 1 列） |
| M33 | 规则说明后取消再完整重问、再取消 | 首次取消提示「现在没有待补的格。」；完整容量题正常 `explain/ENTAILED`；再次取消同提示 |
| M34 | 单线延误后误改单数，再按提示完整重写 | 误改收到 `clarify/followup`「暂不支持只改一个数……请完整写一句」；重写后 `explain/ENTAILED/compute` |
| M35 | 重叠改窗写成反序 `[12,8)`，再改对 `[8,12)` | 反序被 `refuse/reversed` 拒算且不覆盖上一问；改对后 `explain/REFUTED`（在 8 相接不算重叠），承接说明正确 |
| M36 | `加 T3 呢` 漏写起止，再补 `T3 占用 [2,3)` | 先追问「哪列车、从几点到几点，不会替你编」；补窗后 `explain/ENTAILED`（峰值 2 ≤ 2） |
| M37 | 全角括号/逗号 `T1 占用［0，4）` | 正常归一为半角占用窗，`explain/ENTAILED` |
| M38 | 输入 `<script>alert(1)</script> 容量怎么判` 再正常提问 | `window.__xss` 为 false，文本按纯文本处理；下一句正常 `explain/ENTAILED` |
| M39 | 无上文先问「为什么」→ 完整容量题 → 再「为什么」 | 首问 `clarify/followup` 说明要接着上一问；后两轮 `explain/ENTAILED` + `why` 复述依据 |
| M40 | 只发 `🙂🙂` 再正常提问 | 首轮 `refuse/NOT_APPLICABLE`（signature 拒答并说明范围），下一句正常 `explain/ENTAILED` |
| M41 | 点示例芯片后把容量 2 改成 1 提交 | 示例填充 `BC 区段容量 2，是否超容量？`，改后正常 `explain/CONFLICT` |

## 五、不同角色需求满足度（定性）

- **专业课教师**：规则说明（最小间隔/容量/超速/可达性/公式）、条款与谓词台账、中英术语辨析、参数改写与 why 复述均可用；`capacity 是 Occupancy 吗` 不再误判成容量题。
- **相关专业学生**：计算题（行程时间/平均速度/每小时能力/换算/重叠/供需/延误）有输入、独立复算与结论；缺格追问能按槽位补，乱答/取消有纠正机制；英文缺参补全可用。
- **不相关专业人士**：术语定义（车头时距/通行能力/占用窗等）、能力清单、范围外问题转交「该找谁」、写诗/翻译/预测/编条款等诚信拦截正常，不会编造。
- **企业级人士**：英文判定与计算、规则、接口/schema、许可证/数据来源、条款定位均可用；批量/商用/监控等范围外请求明确转交。
- **其他角色**：开放/外行/玩笑式问题大多被导向能力、术语或转交，不越权作答；「早上好」等寒暄不再落未识别。

## 六、如实保留的边界

- 90 人仍为固定画像脚本模拟，不是真人；并发仍是同任务同步触发，未做慢网压测。
- `M35` 反序窗 `[12,8)` 仍拒算、不自动交换端点；`M36` 漏写起止只追问、不编时间；`M40` 表情符号仍按范围外拒答（说明四类范围），不假装理解情绪。
- `T03` 的「加 T3 占用 [8,12) 呢」修复是窄口（「加 [车次]」口令），不是任意自然语言追加。
- 英文整句答案仍是中英对照输出；术语 vs 谓词只支持已登记谓词与术语的对比，不扩展到任意英文词对。
- 第 12 轮遗留的 M07 英文表外回应 `en_unsupported`、S18 单位口径 `unit_ambiguous`、M04 非慢网压测等边界仍如实保留。