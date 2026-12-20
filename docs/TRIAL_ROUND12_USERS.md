# 第 12 轮多角色真实网页试用报告（90 人 × 3 问 + 31 项误操作）

- **口径**：90 位**模拟画像**（非真人实验），每人 3 问，共 270 轮；全程在内置浏览器打开本机 `http://127.0.0.1:8765/` 的「问一句」页签，通过真实输入框/按钮逐轮点击，每轮前点「新会话」。
- **被测版本**：N108 之后（基线 3378 passed）先跑一遍；发现四处可收口问题（见第 5 节），修复为 N109 后**整套 270 轮 + 31 项误操作重新跑一遍**。修复前原始记录另存为 `outputs/trial_round12_raw_pre_fix.jsonl`、`outputs/trial_round12_misops_raw_pre_fix.jsonl`。
- **计划与采集**：`outputs/trial12_plan.py` 生成 `outputs/trial_round12_plan.json`；`outputs/trial12_collector.py`（`127.0.0.1:8767`）记录每次 UI 快照；自动矩阵 `outputs/trial12_matrix.md`。问题集全部换新，覆盖 N107/N108 新流程、规则/公式说明、四类判定、计算改参数、双语、澄清/取消/跨题型、转交、诚信、元信息。
- **原始数据**：修复后 `outputs/trial_round12_raw.jsonl`（270 行）、`outputs/trial_round12_misops_raw.jsonl`（31 行）；无错误气泡、无缺动作标记、无 `signature` 兜底。

## 1. 结果总览（修复后 270 轮）

| 指标 | 计数 |
|---|---:|
| 轮次 | 270 |
| 动作 `explain / clarify / refuse` | 219 / 15 / 36 |
| 结论 `— / ENTAILED / REFUTED / CONFLICT / NOT_APPLICABLE` | 153 / 46 / 23 / 3 / 45 |
| 模式 `meta / definition / — / compute / handoff / capability / bilingual / integrity` | 93 / 44 / 46 / 37 / 32 / 10 / 4 / 4 |
| `signature` 兜底 | **0 / 270**（0 / 90 位用户） |
| 规则说明（N105，meta） | 覆盖在 93 轮 meta 中，中英文均有 |
| 公式说明（N106，meta） | 覆盖在 93 轮 meta 中，中英文均有 |
| 澄清 `clarify` | 15 轮，全部是「缺哪一格/补错拒收/单位不明/等待态追问/取消」设计内澄清 |

按角色：

| 角色 | 人数 | 轮次 | explain | clarify | refuse |
|---|---:|---:|---:|---:|---:|
| 专业课教师 T01–T10 | 10 | 30 | 26 | 4 | 0 |
| 相关专业学生 S01–S20 | 20 | 60 | 49 | 11 | 0 |
| 不相关专业人士 L01–L20 | 20 | 60 | 45 | 0 | 15 |
| 企业级人士 E01–E10 | 10 | 30 | 30 | 0 | 0 |
| 其他角色 O01–O30 | 30 | 90 | 69 | 0 | 21 |

- 教师 4 轮 `clarify` 是设计内：T01 缺车次超速等待 `train`、T03 删 T2 后等待 `other_trains`、T05 教材泛指「某段」缺窗及后续「间隔改成 5 分钟呢」仍等窗。
- 学生 11 轮 `clarify` 是设计内：英文缺距离/速度/需求/间隔线索（S10–S13）、缺占用窗/单窗待补（S14–S16）、`取消`（S16-2）、显式限速与无单位速度两读法相反（S18-2）及其「为什么」复述待补（S18-3）。
- 不相关人士 15 轮与其他角色 21 轮 `refuse` 全部是转交（handoff）、诚信拦截或否定式说明，不冒充会答。
- 逐人 90 行明细见 `outputs/trial12_matrix.md` 的「90 人逐人矩阵」。

## 2. 本轮验证到的能力面

1. **超速缺车次追问与补车次**（N108）：T01 `限速 80 跑 90 超速吗` → `clarify` 等 `train`；答 `T1` → `explain/REFUTED` 差值 10；`为什么` 复述上一问。S18 带车次无单位超速正常计算。
2. **等待补格态新问题切换**（N108）：M08 等待窗时整句容量题直接 `ENTAILED`，再发间隔题 `ENTAILED`；M15 删车后重发单窗容量题按新问题自己的澄清接手，不再 `〔没收〕`。
3. **中英混写与英文流量题承接**（N108+N109）：T02/T10/M21/M23/M30/M31 的计算、改需求、`为什么` 均走 `compute` 并带独立复算 2/2；修复后 M31 中文改需求由失败变 300。
4. **四类判定与八类计算**：容量、最小间隔、超速、可达性；行程时间、平均速度、每小时能力、供需比、单位换算、同单位求和、单线延误、区间重叠继续复现。
5. **规则/公式说明与边界诚实**：meta 出口讲实际规则/算式不替缺值题下结论；国标数值问法如实说本地 53 条铁路条款没有数值规定；预测/优化/实时/闲聊给交接单；诱导编造走诚信拦截。

## 3. 31 项误操作（真实网页 UI）

完整快照与逐项文本见 `outputs/trial12_matrix.md` 的「误操作复测」；下表为结论摘要。

| 编号 | 误操作 | 修复后结果 |
|---|---|---|
| M01 | 空提交 | 提示「请先输入问题（不能为空）」，日志 0 条 |
| M02 | 纯空格提交 | 同上，日志 0 条 |
| M03 | 连点发送两次 | 只产生 1 问 1 答，不重复提交 |
| M04 | 发送中再点发送并保留输入 | 点可见的等待按钮触发忙碌提示「上一条还在发送中…（你输入的内容已保留）」，输入框新内容保留，日志仍 1 问 1 答 |
| M05 | 发送中立即「新会话」 | 旧响应被丢弃，新会话日志 0 条 |
| M06 | 点示例芯片 | 芯片只填入不自动发；发送后 `clarify/window_fix`，点「接着问」自动补两窗并 `explain/REFUTED`，共 2 问 2 答 |
| M07 | 英文澄清连拒两次后重问 | 乱答被拒收保持澄清，词表外回应 `refuse/en_unsupported`，完整重问回到英文澄清（不崩溃） |
| M08 | 等待窗时发整句容量题 | 第 2 轮直接 `explain/ENTAILED` 判容量，第 3 轮间隔整句也 `ENTAILED` |
| M09 | 澄清中取消后重问 | 「取消」→〔放弃〕该格；再发完整题 `explain/ENTAILED` |
| M10 | 70KB 超长输入后恢复 | 返回 `too_large` 错误气泡；下一句正常恢复 `ENTAILED` |
| M11 | 切术语表页签再切回 | 会话日志保留（2→2） |
| M12 | 英文缺速度先补错再补对 | `100` 被 `[Not accepted]` 并保持等待；补 `90 km/h` 得 `compute/ENTAILED` |
| M13 | 逆序窗后一次补两车 | 首轮 `clarify/inverted`；补两车后 `ENTAILED` |
| M14 | 计算题改不允许量再改允许量 | `距离改成 90 km/h 呢` → `clarify/followup` 明说名义与单位矛盾并给正确改法；`速度改成 100 km/h 呢` → 重算 72 |
| M15 | 删车后重发单窗容量题 | `ENTAILED` →「去掉 T2 呢」等待 `other_trains` → 重发单窗容量题按新问题自己的澄清接手（仍等 `other_trains`）→「没有别的列车」`ENTAILED/partial_occupancy` |
| M16 | 跨题型 容量→间隔→容量 | 三步 `ENTAILED → REFUTED(space) → CONFLICT(space)`，均注明跨题型沿用 |
| M17 | 英文可达性后中文跨题型短句 | `clarify/followup` 说明无窗可沿用、不凭空补；下一句完整题 `ENTAILED` |
| M18 | 国标数值问法 | `meta` 如实说明只查本地 T/ITS 0293 铁路 53 条、无数值规定，不编条款号 |
| M19 | 空会话首句跨题型短句 | `clarify/followup` 说明没有上一问可沿用；下一句完整容量题 `ENTAILED` |
| M20 | 规则问法带具体数字 | 带数字规则问法走缺窗澄清；未带问号的「容量 2 怎么判」被按补窗拒收一次并说明〔没收〕原因，仍等补格 |
| M21 | 公式问法混英文流量数据 | 中文公式问法 + 完整英文数据直接算 `REFUTED/compute` 150；英文追问缺 demand 回 `clarify/bilingual` |
| M22 | 规则说明→具体判定→为什么 | `meta → ENTAILED → ENTAILED`（复述上一问，不重判） |
| M23 | 公式说明→计算→换参数 | `meta → compute 150 → 需求改成 2100 得 300` |
| M24 | 重复同一公式问法两次 | 两次一致 `meta`，日志 4 条 |
| M25 | 单线延误计算后「为什么」 | `meta → compute/ENTAILED` 数值 2 → `why` 复述原答复 |
| M26 | 规则问法后直接输入「取消」 | 非澄清态「取消」按未识别 `refuse/signature` 安全兜底 |
| M27 | 英文规则问法全大写且多问号 | 仍识别为英文 `meta` 规则说明 |
| M28 | 缺车次超速→补错→补车次→why | 首轮等 `train`；补 `80 km/h` 被拒收「这一格只收车次」；补 `T1` `REFUTED`；`why` 复述 |
| M29 | 等待车次时取消再重问 | 「取消」→〔放弃〕；完整超速题 `REFUTED` |
| M30 | 英文供需→改需求→why | 三步均 `compute/REFUTED`：150 → 300 → 复述 |
| M31 | 中英混写供需→中文改需求→why | 150 → 300 → 复述（N109 修复；修复前第 2 轮掉承接说明） |

**误操作结论**：空输入、重复提交、发送中键入保留、新会话隔离、切页签、超长输入、错误后恢复、澄清拒收/取消、跨题型短句、规则/公式带数、单位/名义矛盾等 31 项均有可预期行为；修复后 M04/M06 的采集脚本也按真实界面行为修正（M04 点可见等待按钮、M06 芯片后补点发送与「接着问」），不是产品缺陷。

## 4. 修复前 → 修复后对比

| 指标 | 修复前（270 轮） | 修复后（270 轮） |
|---|---:|---:|
| `explain / clarify / refuse` | 217 / 17 / 36 | 219 / 15 / 36 |
| `signature` | 1（L04-3） | 0 |
| 模式 `handoff` | 31 | 32 |
| 模式 `compute` | 35 | 37 |

逐条变化：

- **T02-2 / T02-3 / M31**：修复前第 2 轮 `clarify/followup`（承接说明找不到「需求」可替换），第 3 轮只能复述旧 150；修复后第 2 轮 `explain/REFUTED/compute` 数值 300，第 3 轮复述 300 的原答复。
- **L04-3**：`讲个冷笑话` 修复前 `refuse/signature`，修复后 `refuse/handoff`。
- **M14-2**：修复前把 `距离改成 90 km/h 呢` 默默按速度重算 80；修复后 `clarify/followup` 明确说名义与单位矛盾，再正确改速度 100 得 72。
- **等待提示**：14 个请求轮次的等待文案由统一占用窗示例改为按槽位给示例（`train` 给 `T1`、`speed_unit` 给 `km/h 或 m/s` 等）。
- 其余轮次与误操作结果保持一致，无回归。

## 5. N109 修复摘要（D-124）

详见 `docs/N109_DESIGN.md`。

1. `src/tfm/nlu/followup.py`：混写 `capacity/demand` 流量题的中文改参数在替换失败时从原话读两值并重写中文规范句；计算题追问名义与单位矛盾时明确提示并给正确改法，不默默改口。
2. `src/tfm/modes/handoff.py`：`chitchat.cues` 补「冷笑话 / 讲个段子 / 说个段子」。
3. `tools/web_template.html`：等待提示按槽位给对应示例；重导 `web/`。
4. `tests/test_n109.py` 新增 13 项；`outputs/analyze_trial12.py` 与 `outputs/trial12_matrix.md` 归档。

## 6. 如实保留的边界与不足

- **画像模拟非真人**：90 人是固定脚本画像 × 3 问，问题集由本轮计划预置，不代表真实用户随机分布；每轮都是真实网页 UI 点击，非直接调 API。
- **T05 教材泛指「某段」**：`utterance._section()` 不认泛指区段，回缺窗澄清；需写字母段名（`BC`/`DE`）或另立评审。
- **S18-2 单位口径**：显式限速 90 km/h + 车次速度 85 无单位，两种读法结论相反，安全返回 `clarify/unit_ambiguous`，补单位后可判。
- **M07 英文词表外回应**：`maybe` 落 `refuse/en_unsupported` 而非 `[Not accepted]`；不影响完整重问。
- **M20-2 / M26**：未带问号的规则问法被按补窗拒收一次；非澄清态「取消」仍 `signature` 拒答。
- **M04 并发验证**：同一 JS 任务内同步触发，未做网络限速或服务端请求取消/排队。
- **会话与部署**：本机 HTTP 仅绑定 `127.0.0.1`，无登录鉴权；会话为进程内 TTL/LRU（默认 1800 秒 / 200 个），重启即清空。
- **GitHub 未 push**：本机 DNS 不可达远端 `github.com`，本轮只在本地提交（如仍如此）。

## 7. 复现方式

```powershell
Set-Location "D:\豆包\基于TSRL的交通领域大模型"
$env:PYTHONPATH="src;."
$env:PYTHONIOENCODING="utf-8"
# 1) 运行本机网页
python -m tfm.serve.http --host 127.0.0.1 --port 8765
# 2) 采集器（需要重跑时在 8767 启动；RESET=1 清空 raw）
$env:RESET="1"; python outputs\trial12_collector.py
# 3) 重新汇总矩阵
python outputs\analyze_trial12.py
# 4) 全量测试与自检
python -m pytest tests -o addopts="" -q
pwsh -NoProfile -ExecutionPolicy Bypass -File .\check_all.ps1
```

数据文件：`outputs/trial_round12_plan.json`、`outputs/trial_round12_raw.jsonl`、`outputs/trial_round12_misops_raw.jsonl`、`outputs/trial_round12_raw_pre_fix.jsonl`、`outputs/trial_round12_misops_raw_pre_fix.jsonl`、`outputs/trial12_matrix.md`。