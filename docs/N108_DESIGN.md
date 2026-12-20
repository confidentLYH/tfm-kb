# N108 设计说明（D-123）：第 11 轮遗留边界收口

## 背景

第 11 轮 90 人 + 27 项误操作报告（[TRIAL_ROUND11_USERS.md](TRIAL_ROUND11_USERS.md)）如实列出的三条边界，在本轮按「不改判定规则、不猜值、只补承接与口径识别」收口：

1. **无车次超速问法**：`限速 80 跑 90 超速吗` 被回成编译器那句含糊的「速度或限速缺失」，没有指出真正缺的是「哪一列车」；会话里也没法只补一个车次。
2. **等待补格态的不完整新问题（M15）**：删车后等 `other_trains` 时，用户重发 `BC 区段容量 2，T1 占用 [0,8)，超容量吗`（自身仍缺「还有别的列车吗」），原实现回 `〔没收〕`，把它当成对上一格的不完整回答。
3. **公式 + 流量数据混写（M21）**：`通行能力怎么算？capacity 1800 veh/h，demand 1950 veh/h` 被中文 NLU 的 `capacity` 关键字抢成铁路区段容量缺值澄清；英文 `is it enough?` 也没被识别为 capacity vs demand 数值题。

## 改动

### 1. 超速缺车次按类追问，并可只补车次

- `src/tfm/nlu/retry.py`：`reading.kind == "speed"` 且原路是 `clarify` 时，走 `_ask()` 按类追问（原来只有 `refuse` 才走），点名缺的是哪一列车。
- `src/tfm/nlu/utterance.py`：`Reading.advice()` 的超速例句沿用用户已给的速度/限速与单位，不再固定举例 132/120；未给的仍用原默认示例。
- `src/tfm/llm/dialog.py`：`SUPPLIABLE` 增加 `train`；`_sentence()` 的 `train` 分支只接受车次（如 `T1`），拒收数值/速度并说明「这一格只收车次」；补进来的车次直接追加到原句，仍由 NLU 重读并走同一条确定性超速管线。
- `src/tfm/compile/compiler.py`：`_p_over_speed` 区分「有速度+限速但没车次」与「速度或限速缺失」两种说明，前者明确「缺少车次（主体）」并给出可照抄例句。
- 仍**不替用户补车次**：单轮只给速度与限速时回 `clarify waiting=train`；用户答 `T1` 后才判。

### 2. 等待补格态收到「带自己判定问法的新问题」时切走

`src/tfm/serve/session.py`：

- 新增 `_explicit_new_question(text)`：只认「以 `?/？/吗` 收尾 + 含数字 + 含自己的判定词」（`超容量 / 超速 / 满足最小间隔 / 是否 / 会不会 / 够不够 / 能到 / 可达 / 重叠吗 / 要多久 / 多少` 等）。
- `_complete_new_question` 在原来的「能独立判出 `ENTAILED/REFUTED/CONFLICT`」之外，再接受「探针结果是 `clarify` 且句子是明显新问题」；命中则清空旧澄清态，按新问题重新走主流程，由新问题自己的澄清接手。
- 不起眼但关键的护栏：`T2 占用 [6,10)`、`T2 占用 [6,10) 行吗`、`没有别的列车`、`取消`、`为什么`、`T1` 都不命中 `_explicit_new_question`，仍按原补格/复述/放弃流程处理。

### 3. 通行能力 vs 需求：中英混写与英文 `is it enough?` 直接算

- `src/tfm/numeric/tasks.py:_p_capacity`：
  - 触发从「必须同时有中文通行能力与需求」扩为：中文两词都在，**或** `capacity` 与 `demand` 同时出现且句中有流量单位（`veh/h`、`vehicles/h`、`pcu/h`、`vph`、`辆/h`、`辆每小时`）。
  - 数值两侧支持 `is / is at / is of / of / = / : / 为 / 是` 等写法；没有流量单位时不会把 `capacity 2, demand 0` 之类的区段容量说法抢成流量题。
- `src/tfm/modes/bilingual.py:_tr_capacity_demand`：先解析 `capacity` / `demand` 两个值；**两个都在时直接转成确定性计算**，不再要求句尾必须出现 `exceed / shortfall / compare` 等比较词；只给一个值时仍先要求比较或 `enough / sufficient / satisfied / meet` 线索才做缺项澄清；一个数都没有时仍交回公式说明/其他出口。
- 计算仍只走 `numeric.solve` + 独立复算，不新增算术路径；带流量单位的数据不再掉进 `clarify/signature`。

## 行为示例

- `限速 80 跑 90 超速吗` → `clarify / waiting=train`：「我听出你在问『超速』，但还差 1 项才能判……1. 是哪一列车（如 T1）……可以照这样说：『T1 速度记为 90，限速 80，是否超速？』」；答 `T1` → `explain / REFUTED`（超限速差值 10）；再说「为什么」复述上一问。
- 删车等待 `other_trains` 时发 `BC 区段容量 2，T1 占用 [0,8)，超容量吗` → 不再 `〔没收〕`，而是新问题自己的澄清「只看到 T1 一条占用窗……除 T1 之外还有别的列车吗」；答「没有别的列车」→ `explain / ENTAILED / partial_occupancy`。
- `通行能力怎么算？capacity 1800 veh/h，demand 1950 veh/h` → `explain / REFUTED / compute`，数值 `150`，独立复算 `2/2`。
- `capacity 1800 veh/h, demand 1950 veh/h, is it enough?` → 英文 `explain / REFUTED / compute`，`demand 1950 exceeds capacity 1800 by 150`，复算 `2/2`。
- `capacity 1800 veh/h, by how much is demand exceeded?` → 仍 `clarify / bilingual` 只问缺的 demand，不猜。

## 边界

- `限速 80 超速吗`（既没车次也没自身速度）仍先追问车次；补 `T1` 后若仍缺速度会继续缺项澄清，不会替用户编速度。
- 新问题判别器是窄句式（问号/吗 + 数字 + 判定词），不是语义理解；写法太口语、不带问号的新问题仍可能按补格拒收，连拒两次后自动当新问题处理。
- 第 11 轮 `M26`（非澄清态直接敲「取消」）仍是未识别 `signature` 拒答；本轮不为控制词另开出口。
- 英文 capacity vs demand 只覆盖已登记单位与写法；词表外仍 `en_unsupported`。
- `src/tfm/llm/dialog.py` 已达 800 行护栏上限，后续再扩 `_sentence` 槽位需先拆分模块。

## 测试

`tests/test_n108.py` 32 项：

- 缺车次超速（三种写法、单位保留、补 T1 后判定并可问为什么、补数值被拒收、带车次原行为不变、缺速度示例）。
- 删车等待态重发不完整新题不被没收并最终收敛、等待窗时收到明显新算题切走、带「行吗」的窗仍按补格受理、没有别的列车/取消仍生效、`_explicit_new_question` 正反例。
- 中英混写公式+数据、中英混写纯数据、英文 `is it enough / sufficient / how do you compute`、英文只给一个值仍澄清、英文无数字仍走公式说明、铁路区段容量不被流量分支抢走、无流量单位不进数值题。
- 全量测试 3346 → **3378 passed / 0 failed**；`check_all.ps1` 全过。