# N98_DESIGN — 英文数值题缺参数澄清与补数 + 修中文「速度被当距离」（D-113）

日期：2026-12-20　来源：用户要求「继续完善」（接 N97）

## 1 目标与原则

- N97 留下的已知边界：英文计算题缺参数仍落 `en_unsupported`（如 `At 80 km/h, what is the travel duration?` 缺距离、`120 km, how long?` 缺速度）；本轮把这些缺口变成**英文 clarify + 下一句补数收敛**；
- 仍走同一条确定性管线：识别到缺项只回澄清（`action=clarify`、`verdict=NOT_APPLICABLE`、`value=None`，明确不是通过），用户下一句补带单位的数后拼回原英文问句重判；不猜单位、不猜值、不调用翻译/生成模型；
- 顺手修一个真实完整性 bug：中文 `numeric/tasks.py` 的 `_DIST_RE` 把 `速度 80 km/h，要跑多久` 里的 `80 km` 当成距离，凭空算出 `60 min`；修后改为澄清缺距离。

## 2 新增/改动

| 文件 | 职责 |
|---|---|
| `src/tfm/modes/bilingual.py` | `_tr_travel_time` / `_tr_speed_from_time` / `_tr_headway_capacity` / `_tr_capacity_demand` / `_tr_gap`：已能认出题型但缺一个必填量时返回 `info = {kind, missing, verb}`（数值题 `verb="compute"`）；一个量都没给时仍返回 None（不抢定义/转交）；`_tr_capacity_demand` 只在出现 `demand` 或流量单位（veh/h 等）时才可能接管，避免 `capacity 2 ... is it over capacity?` 被 `over` 抢成缺 demand；`_clarify_en` 支持 `verb` 与更准确的「下一句补上」提示；`answer_english` 补四种数值题的示例 |
| `src/tfm/modes/clarify_en.py` | 补答槽位新增 `distance` / `speed` / `time` / `capacity_flow` / `demand`；距离、速度、用时、流量都必须带单位，裸数拒收；速度单位归一（kph/km per hour → km/h，mps/m per second → m/s），用时归一（h/hr → hours，min → minutes），流量归一 veh/h；补容量/需求时若用户明确说的是另一个量（如等 demand 却说 `capacity 1800 veh/h`）拒收并说明缺的是哪个 |
| `src/tfm/numeric/tasks.py` | `_DIST_RE` 加负前瞻：排除 `/`、`per`、`每` 及紧邻字母，`80 km/h` / `80 公里每小时` / `80 千米每小时` 里的数字不再被当作距离；`_p_travel_time` 在「只给速度 + 问多久」时返回 `NOT_APPLICABLE` 并挂 `missing=["距离"]`（此前直接返回 None 或误算） |
| `src/tfm/nlu/followup.py` | `_RE_DIST_Q` / `_RE_ORIG_DIST` 同步加 `/`、`per`、`每`、紧邻字母守卫，中文改速度说法 `换成 100 公里每小时呢` 不被同时识别成改距离 |
| `tests/test_n98.py`（新） | 47 项，见 §4 |
| `tests/test_n97.py` | 原 `test_At_80kmh不再是距离` 的断言从「`en_unsupported`」更新为「英文澄清缺距离、不产生伪结论」 |

## 3 支持的说法（实测）

- **行程时间缺一项**：`At 80 km/h, what is the travel duration?` → 缺 `distance (e.g. 120 km)`；补 `120 km` → `90 min`；接着 `Why?` 可复述，`What if the speed is 100 km/h?` → `72 min`；`120 km, how long?` / `120 km, what is the travel duration?` / `How long does 120 km take?` → 缺 `speed (e.g. 80 km/h)`；补 `80 km/h` → `90 min`；
- **平均速度缺一项**：`120 km, what is the average speed?` → 缺 `time (e.g. 2 hours)`；补 `2 hours` → `60 km/h`，再 `What if the distance is 240 km?` → `120 km/h`；补 `90 minutes` → `80 km/h`；`2 hours, what is the average speed?` → 缺 `distance (e.g. 120 km)`；补 `180 km` → `90 km/h`；
- **每小时能力缺间隔**：`How many trains per hour?` / `minimum headway, how many trains per hour?` → 缺 `minimum headway (e.g. 3 minutes)`；补 `3 minutes` → `20 trains/hour`，再 `What if the headway is 4 minutes?` → `15`；
- **最小间隔判定缺间隔值**：`BC section, is the minimum headway satisfied?` → 缺 `minimum separation (e.g. 3 minutes)`；补 `3 minutes` → 继续走 N97 英文窗口澄清（`window_fix`），再补 `T1 [0,3), T2 [7,8)` → `ENTAILED`；
- **通行能力与需求缺一项**：`capacity 1800 veh/h, by how much is demand exceeded?` → 缺 `demand value (veh/h, e.g. demand 1950 veh/h)`；补 `1950 veh/h` → 超出 `150`；`demand 1950 veh/h, what is the shortfall?` / `capacity 1800 veh/h, what is the shortfall?` → 缺另一方，补 `capacity 1800 veh/h` / `demand 1950 veh/h` → 超出 `150`；
- **拒收但保持等待**：裸数 `80`、单位不对（等 speed 却答 `120 km`）、等 demand 却答 `capacity 1800 veh/h` → `[Not accepted]` 英文提示；`cancel` 取消；
- **不劫持**：`What is the travel duration?` 仍按术语未收录；`what is the shortfall between capacity and demand?`、`How long is the transfer time at the station?`、`How long does the transfer take?` 仍走术语/转交；`BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?` 仍是容量判定 `ENTAILED`。

## 4 测试

新增 `tests/test_n98.py` 47 项，覆盖：`translate()` 缺项信息（11 条）与不抢数值题（5 条）；英文容量/最小间隔判定不被新逻辑误抢；英文计算澄清文案与示例、能力自述与转交优先；英文会话补距离/速度/用时/间隔/流量后计算并继续追问；裸数与错单位拒收；等 demand 却答 capacity 关键字拒收；直接给带单位流量可收；取消；中文 `速度 80 km/h / 公里每小时 / 千米每小时，要跑多久` 均改为澄清缺距离且 `value=None`；`速度 80 km/h，平均速度是多少` 也缺距离；正常中英文行程时间仍算出 90；中文会话补 `120 km` → 90，再追问 `换成 100 公里每小时呢` → 72。

## 5 复验与边界（已实现并自检）

- 全量：**3112 passed / 0 failed**（3065→3112）；`check_all.ps1` `TOTAL=3112 FAIL=0 ERR=0`；
- 边界：英文数值题仍需题面自带至少一个量（一个量都没给时按定义/转交/未支持处理，不主动变成数值澄清）；补答数值必须带单位（裸数不收）；不调用翻译/生成模型；`answer.py` 仍为 800 行护栏；`bilingual.py` 503 行、`clarify_en.py` 184 行、`numeric/tasks.py` 582 行；本轮无数据文件变化，`web/` 无需重导。