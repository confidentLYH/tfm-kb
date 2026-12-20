# N97_DESIGN — 英文多轮追问承接与英文澄清补答（D-112）

日期：2026-12-20　来源：用户要求「继续完善」（接 N96）

## 1 目标与原则

- N95/N96 之后英文已能答一轮完整问句，但**第二轮接不上**：问完判定题追问 `Why?` / `What if capacity is 1?` / `Add T3 occupying [10,12)` / `Remove T2`，或追问澄清后用英文补 `T1 [0,3), T2 [7,8)` / `capacity 2`，全部落 `en_unsupported` 或卡在中文澄清槽位；
- 英文多轮仍走**同一条确定性管线**：追问只对上一轮英文原话做**定点改写**（每次只改一格），补出的完整英文问句再交回 `answer()` → `bilingual.answer_english()`，不新增判定规则、不猜值、不调用翻译/生成模型；
- 英文提示、复述、拒收文案用英文；`why_text` 末尾照旧附原答（含中文原答）供核对；中文追问与澄清旧行为不动。

## 2 新增/改动

| 文件 | 职责 |
|---|---|
| `src/tfm/modes/followup_en.py`（新） | 英文追问解析与改写：`is_why` / `is_english` / `plan` / `why_text`；支持判定题（capacity / gap / speed）的 `Why?`、改容量、改区间隔、改限速/车速、改区段（`XY` / `the XY`）、加窗、已有车原位换窗、删窗（删光则提示至少留一段）、缺信息问窗/问车；支持计算题（travel_time / speed_from_time / headway_capacity / capacity_demand / interval_overlap）改速度/距离/时间/间隔/需求/容量/单段或两段窗；无上文孤儿 `Why?` 给英文说明；每次返回一份完整英文问句（`Plan(kind=..., question=..., note=...)`） |
| `src/tfm/modes/clarify_en.py`（新） | `EnglishClarify`：保存原英文问句与原始 clarify 输出，按槽位（`window_fix` / `capacity` / `min_gap` / `speed_limit` / `section`）解析英文补充（`T1 [0,3), T2 [7,8)`、`T1 occupies …`、`T1 from 0 to 3`、`capacity 2`、`minimum separation 9 minutes` 等），用插入方式拼回原英文问句后重跑 `ask_json()`；认不出抛 `SupplyRejected` 英文提示 |
| `src/tfm/nlu/followup.py` | `_is_why` 接英文整句（委托 `followup_en.is_why`）；`plan()` 检测到纯英文委托 `followup_en.plan(turn)` 并包成 `Plan`；`why_text(turn, english=False)` 支持英文复述 |
| `src/tfm/serve/session.py` | `_ask_and_turn` 对英文 clarify 用 `EnglishClarify`，中文仍用 `ClarifySession`；`_notice` 对英文 question 给英文 caveat `This is a follow-up notice, not a verdict`；`_supply` 接英文取消词 `_CANCEL_EN`、英文拒收文案、`last_note` 写入 `followed`、等待态英文 why 复述；`step` 的 why 分支按 `is_english(req.question)` 调 `why_text(..., english=True)` |
| `tools/ask.py` | CLI 同步英文 clarify / 英文 why 复述 / 英文拒收 |
| `src/tfm/modes/bilingual.py` | 修 `_DIST_RE`：原正则把 `80 km/h` 里的 `80 km` 读成距离，导致 `At 80 km/h, what is the travel duration?` 被翻成 `80 km，80 km/h，多久到` 并给出伪结论 60 min；加 `(?!\s*(?:/|per\b))` 后不再误读，该句现如实落 `en_unsupported`（英文计算缺参数 clarify 尚未实现） |
| `tests/test_n97.py`（新） | 39 项，见 §4 |

## 3 支持的说法（实测）

- **Why**：`Why?` / `Why is that?` / `How do you know?` / `How so?` / `Explain that` / `Basis?` → 英文复述上一轮 verdict、规范句与原答，不重判；首句孤儿 `Why?` → 英文说明「没有上一问」；
- **判定题追问**：
  - 容量：`What if capacity is 1?`（`ENTAILED` → `CONFLICT`）、`What if section is XY?`（`XY track segment …`）、`What if the section is XY?`；
  - 间隔：`What if minimum separation is 9 minutes?`（`ENTAILED` → `REFUTED`）；
  - 超速：`What if the speed limit is 130 km/h?`（`REFUTED` → `ENTAILED`）、`What if T1 speed is 140 km/h?` / `What if T1 is running at 140 km/h?`（`ENTAILED` → `REFUTED`，并保留上一次已改的限速）；
  - 窗操作：`Add T3 occupying [10,12)` / `Also T3 [10,12)` / `What if T3 [10,12)?` → 追加；`What if T2 occupies [8,11)?` → 已有车原位换窗（不是叠加）；`Remove T2` → 去一段；`Remove T1 and T2` → 删光时提示至少留一段，不替你编；
- **计算题追问**：`What if the speed is 100 km/h?`（90 → 72 min）、`What if the distance is 240 km?`（72 → 144 min）、`What if the time is 3 hours?`（平均速度 90 → 60 km/h）、`What if the headway is 4 minutes?`（20 → 15 trains/h，保留 `headway` 词）、`What if demand is 2000 veh/h?`（短差 200）、`What if capacity is 1600 veh/h?`（短差 350）、`What if it is 2000 veh/h?` → 说明要改容量还是需求、不猜；重叠题 `What if T2 occupies [8,11)?`、`What if T1 [0,8) and T2 [7,10)?`；
- **澄清补答**：缺窗后补 `T1 [0,3), T2 [7,8)` → `ENTAILED`，再 `Why?` 可复述，再改间隔 `REFUTED`；缺容量后补 `capacity 2` → `ENTAILED`，再 `What if capacity is 1?` → `CONFLICT`；答非所问 `I do not know` → `[Not accepted]` 英文提示且保持等待；`cancel` 取消等待并英文确认；
- **不劫持**：完整新英文问句（如 `Do T1 [0,8) and T2 [6,10) intersect?` 或重新打一遍完整容量题）不当作追问；
- **不回归**：中文追问（为什么 / 容量改成 1 / 再加 T3 / 补窗）与中英混合追问仍走原路径。

## 4 测试

新增 `tests/test_n97.py` 39 项，覆盖：英文判定/计算题可被 `remember` 承接；英文 Why 复述与多种说法、孤儿 Why；判定题改容量/换区段/加窗/换窗/删窗/缺窗/跨题型/新问题不劫持/改间隔/改限速与车速；计算题改速度、距离、时间、间隔、需求、容量、单段及两段重叠与裸数不猜；`At 80 km/h` 不再被读成距离；英文澄清补窗/补容量/拒收/取消；`SessionStore` 英文多轮闭环、计算多轮、超速多轮、英文孤儿 Why caveat、中文追问旧行为不回归、英文首轮后中文追问仍可接。

## 5 复验与边界（已实现并自检）

- 全量：**3065 passed / 0 failed**（3026→3065）；`check_all.ps1` `TOTAL=3065 FAIL=0 ERR=0`；
- 边界：英文追问仍只覆盖 `followup_en.py` 里登记的句式与槽位（其他自然说法不猜）；英文计算题**缺参数**的澄清尚未实现（如 `At 80 km/h, what is the travel duration?` 目前如实 `en_unsupported`）；英文多轮与中文一样只活在进程内会话；不调用翻译/生成模型；`answer.py` 仍为 800 行护栏未变；`bilingual.py`、`followup_en.py`、`clarify_en.py`、`nlu/followup.py`、`serve/session.py` 均低于 800 行护栏；本轮无数据文件变化，`web/` 无需重导。